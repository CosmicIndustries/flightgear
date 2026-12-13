#!/usr/bin/env python3
"""Engine sounds from real recordings for FlightGear aircraft (see ../CREDITS.md).

As a module:
  sound_xml(engines, base=None, base_dir=None, drop=())  -> FlightGear sound XML text
     engines: list of (index, kind) with kind piston | turboprop | turbojet | none
     base:    an existing sound file to keep everything from except its engine sounds;
              entries whose <path> matches one of `drop` (substring, case-insensitive)
              are removed, and their <position> is reused for the same engine index.
     base_dir: the base file's own folder as an Aircraft/... path, for its relative paths.
As a script:
  gen_sounds.py ACROOT    write the fleet's sound files (see FLEET) into ACROOT/<dir>/

Pack (installed into each plane's own Sounds/real/): piston-idle, piston-cruise, piston-start,
turboprop (the turbojet kind needs a turbojet.wav added beside them). All 44.1 kHz 16-bit mono, levelled, loops seamless. Any WAV a sound
file still references that is under 8 KB is copied lengthened to Sounds/real/aax/,
because FlightGear's AeonWave backend cannot load files that short.
"""
import copy, os, re, sys, wave
import xml.etree.ElementTree as ET

def pack(d):
    """FlightGear finds Aircraft/<dir>/... only inside an aircraft folder, so each plane carries its own copy."""
    return "Aircraft/%s/Sounds/real/" % d
MIN_DATA_BYTES = 8192

# Reference speeds of the recordings: pitch 1.0 at these values.
PISTON_IDLE_RPM = 950.0     # Piper, ground idle before run-up (cabin)
PISTON_CRUISE_RPM = 2250.0  # Cessna 172S, Lycoming IO-360-L2A, 2250 rpm cruise (outside)


def _el(tag, text=None, **children):
    e = ET.Element(tag)
    if text is not None:
        e.text = str(text)
    for k, v in children.items():
        e.append(v if isinstance(v, ET.Element) else _el(k.replace("_", "-"), v))
    return e


def _scaled(tag, prop, factor, offset, lo, hi):
    e = ET.Element(tag)
    for k, v in (("property", prop), ("factor", factor), ("offset", offset), ("min", lo), ("max", hi)):
        s = ET.SubElement(e, k); s.text = str(v)
    return e


def _cond(*props):
    c = ET.Element("condition")
    parent = c
    if len(props) > 1:
        parent = ET.SubElement(c, "and")
    for p in props:
        if p.startswith("!"):
            n = ET.SubElement(parent, "not"); ET.SubElement(n, "property").text = p[1:]
        else:
            ET.SubElement(parent, "property").text = p
    return c


def _above(prop, value):
    c = ET.Element("condition")
    g = ET.SubElement(c, "greater-than")
    ET.SubElement(g, "property").text = prop
    ET.SubElement(g, "value").text = str(value)
    return c


def _fx(group, name, mode, path, cond, volume=None, pitch=None, position=None):
    e = ET.Element(group)
    ET.SubElement(e, "name").text = name
    ET.SubElement(e, "mode").text = mode
    ET.SubElement(e, "path").text = path
    e.append(cond)
    if volume is not None: e.append(volume)
    if pitch is not None: e.append(pitch)
    if position is not None:
        e.append(copy.deepcopy(position))
        ET.SubElement(e, "reference-dist").text = "10"
        ET.SubElement(e, "max-dist").text = "3000"
    return e


def engine_fx(idx, kind, position=None, pk=None):
    PACK = pk
    eng = "/engines/engine[%d]/" % idx
    rpm, out = eng + "rpm", []
    if kind == "piston":
        out.append(_fx("crank", "start-%d" % idx, "once", PACK + "piston-start.wav",
                       _cond(eng + "cranking"), position=position))
        out.append(_fx("engine", "idle-%d" % idx, "looped", PACK + "piston-idle.wav", _cond(eng + "running"),
                       _scaled("volume", rpm, -0.0006, 1.45, 0.0, 0.85),
                       _scaled("pitch", rpm, 1 / PISTON_IDLE_RPM, 0, 0.55, 1.6), position))
        out.append(_fx("engine", "cruise-%d" % idx, "looped", PACK + "piston-cruise.wav", _cond(eng + "running"),
                       _scaled("volume", rpm, 0.0005, -0.35, 0.0, 1.0),
                       _scaled("pitch", rpm, 1 / PISTON_CRUISE_RPM, 0, 0.4, 1.35), position))
    elif kind == "turboprop":
        # PT6 whine barely changes pitch with prop rpm; gas-generator spool-up is in the volume
        out.append(_fx("engine", "turboprop-%d" % idx, "looped", PACK + "turboprop.wav",
                       _above(rpm, 60),        # some FDMs model a turboprop without a "running" flag
                       _scaled("volume", rpm, 0.00035, 0.25, 0.25, 1.0),
                       _scaled("pitch", rpm, 0.00018, 0.66, 0.75, 1.1), position))
    elif kind == "turbojet":
        out.append(_fx("engine", "turbojet-%d" % idx, "looped", PACK + "turbojet.wav",
                       _above(eng + "n1", 5),
                       _scaled("volume", eng + "n1", 0.012, -0.1, 0.0, 1.0),
                       _scaled("pitch", eng + "n1", 0.009, 0.25, 0.5, 1.2), position))
    return out


def extras():
    """Wind and ground roll, from FlightGear's own sound set (these files load in AeonWave)."""
    wind = _fx("wind", "wind", "looped", "Sounds/wind.wav", _cond("/sim/current-view/internal"),
               _scaled("volume", "/velocities/airspeed-kt", 0.004, 0, 0, 0.6),
               _scaled("pitch", "/velocities/airspeed-kt", 0.002, 0.8, 0.8, 1.4))
    roll = _fx("rumble", "roll", "looped", "Sounds/rumble.wav", _cond("/gear/gear[0]/wow"),
               _scaled("volume", "/velocities/groundspeed-kt", 0.015, 0, 0, 0.7),
               _scaled("pitch", "/velocities/groundspeed-kt", 0.01, 0.6, 0.6, 1.3))
    return [wind, roll]


def _engine_index(fx):
    m = re.search(r"/engines/engine(?:\[(\d+)\])?/", ET.tostring(fx, encoding="unicode"))
    return int(m.group(1) or 0) if m else None


def sound_xml(engines, base=None, base_dir=None, drop=(), d=None):
    positions = {}
    if base:
        root = ET.parse(base).getroot()
        fxroot = root.find("fx")
        for fx in list(fxroot):
            path = (fx.findtext("path") or "").strip()
            if path and not path.startswith(("Aircraft/", "Sounds/")) and base_dir:
                fx.find("path").text = base_dir.rstrip("/") + "/" + path       # make relative paths absolute
            if fx.find("property") is None and fx.find("condition") is None and fx.find("volume/property") is not None:
                # FlightGear 2024 reports a sound with neither as misconfigured (a pop-up error):
                # play it while its own volume property is above zero, which is what it meant
                fx.append(_above(fx.find("volume/property").text.strip(), 0.001))
            if any(d.lower() in path.lower() for d in drop):
                i = _engine_index(fx)
                if i is not None and fx.find("position") is not None and i not in positions:
                    positions[i] = fx.find("position")
                fxroot.remove(fx)
    else:
        root = ET.Element("PropertyList"); fxroot = ET.SubElement(root, "fx")
        for e in extras():
            fxroot.append(e)
    for idx, kind in engines:
        for e in engine_fx(idx, kind, positions.get(idx), pack(d)):
            fxroot.append(e)
    ET.indent(root, space="  ")
    return '<?xml version="1.0"?>\n<!-- Generated by fgfs-mga aircraft/real-sounds/src/gen_sounds.py.\n' \
           '     Engine sounds are real recordings; sources and licenses in Sounds/real/CREDITS.md. -->\n' \
           + ET.tostring(root, encoding="unicode") + "\n"


def lengthen_short(xml_text, acroot, fgroot, d):
    """Repoint every WAV under MIN_DATA_BYTES to a lengthened copy in <dir>/Sounds/real/aax/."""
    def resolve(p):
        if p.startswith("Aircraft/"):
            return os.path.join(acroot, p[len("Aircraft/"):])
        return os.path.join(fgroot, p)
    root = ET.fromstring(xml_text)
    done = {}
    for fx in root.iter():
        pe = fx.find("path")
        if pe is None or not (pe.text or "").strip().endswith(".wav"):
            continue
        p = pe.text.strip(); f = resolve(p)
        if not os.path.isfile(f):
            continue
        with wave.open(f) as w:
            prm = w.getparams(); data = w.readframes(prm.nframes)
        if prm.nframes <= 0 or not data:
            raise ValueError("cannot lengthen empty WAV referenced by sound XML: %s" % f)
        if len(data) != prm.nframes * prm.nchannels * prm.sampwidth:
            raise ValueError("truncated WAV data referenced by sound XML: %s" % f)
        if len(data) >= MIN_DATA_BYTES:
            continue
        name = re.sub(r"[^A-Za-z0-9_.-]", "_", p.replace("Aircraft/", "").replace("/", "_"))
        dst = os.path.join(acroot, d, "Sounds", "real", "aax", name)
        if p not in done:
            looped = (fx.findtext("mode") or "").strip() == "looped"
            frame = prm.sampwidth * prm.nchannels
            if looped:
                out = data * (-(-MIN_DATA_BYTES // max(len(data), 1)))
            else:
                sil = (b"\x80" if prm.sampwidth == 1 else b"\x00") * frame
                out = data + sil * (-(-(MIN_DATA_BYTES - len(data)) // frame))
            os.makedirs(os.path.dirname(dst), exist_ok=True)
            with wave.open(dst, "wb") as o:
                o.setparams(prm); o.writeframes(out)
            done[p] = pack(d) + "aax/" + name
        pe.text = done[p]
    return '<?xml version="1.0"?>\n' + ET.tostring(root, encoding="unicode") + "\n", sorted(done)


# dir, sound file to write, engines, base sound file (Aircraft/... or None), engine samples to drop
FLEET = [
    ("Cosmic-AT502B", "at502b-sound.xml", [(0, "turboprop")], None, ()),
    ("Cosmic-AT802", "at802-sound.xml", [(0, "turboprop")], None, ()),
    ("Cosmic-Citabria", "citabria-sound.xml", [(0, "piston")], None, ()),
    ("Cosmic-Decathlon", "decathlon-sound.xml", [(0, "piston")], None, ()),
    ("PA28", "PA28R-201-sound.xml", [(0, "piston")], "Aircraft/PA28/Sounds/sound.xml",
     ("engine.wav", "engine-idle", "engine-start", "engine-crank")),
    ("SenecaII", "PA44-180-sound.xml", [(0, "piston"), (1, "piston")], "Aircraft/SenecaII/SenecaII-Sound.xml",
     ("wasp.wav", "cranking.wav", "engstart.wav", "coughing.wav")),
    ("Cessna337", "Cessna337-real-sound.xml", [(0, "piston"), (1, "piston")], "Aircraft/Cessna337/Cessna337-sound.xml",
     ("Engine_Continental", "cranking.wav", "engstart.wav", "coughing.wav")),
]


def set_sound_path(set_text, path):
    """Point a -set.xml at a sound file: replace <sim><sound><path>, or add one after <sim>."""
    block = "<sound>\n\t\t\t<path>%s</path>\n\t\t</sound>" % path
    if re.search(r"<sound>\s*<path>[^<]*</path>\s*</sound>", set_text):
        return re.sub(r"<sound>\s*<path>[^<]*</path>\s*</sound>", block.replace("\\", "\\\\"), set_text, count=1)
    return re.sub(r"(<sim>)", r"\1\n\t\t" + block.replace("\\", "\\\\"), set_text, count=1)


def main():
    if sys.argv[1] == "set":            # gen_sounds.py set SETFILE Aircraft/.../x-sound.xml
        f, path = sys.argv[2], sys.argv[3]
        t = open(f).read(); t2 = set_sound_path(t, path)
        if t2 != t:
            open(f, "w").write(t2); print("sound path set:", f)
        return
    acroot = sys.argv[1]
    fgroot = sys.argv[2] if len(sys.argv) > 2 else os.path.expanduser("~/.fgfs/fgdata_2024_1")
    for d, name, engines, base, drop in FLEET:
        if not os.path.isdir(os.path.join(acroot, d)):
            print("skip %s (not installed)" % d); continue
        bf = os.path.join(acroot, base[len("Aircraft/"):]) if base else None
        bdir = os.path.dirname(base) if base else None
        txt = sound_xml(engines, bf, bdir, drop, d)
        txt, fixed = lengthen_short(txt, acroot, fgroot, d)
        open(os.path.join(acroot, d, name), "w").write(txt)
        print("wrote %s/%s  engines %s  lengthened %s" % (d, name, engines, fixed or "-"))


if __name__ == "__main__":
    main()
