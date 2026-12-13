#!/usr/bin/env python3
"""Make the Skymaster's sounds load under FlightGear's AeonWave sound backend.

Usage: fix_short_sounds.py STOCK_C337_DIR FG_ROOT OUT   (run after the other build_*.py)

AeonWave (aaxBufferReadFromStream) refuses WAV files under about 4 KB with
"Invalid type reference", and one of them (engstart.wav) even corrupts its heap.
The stock Cessna337 uses five such clips: the three panel button clicks and the
shared starter sounds Sounds/cranking.wav and Sounds/engstart.wav. Under AeonWave
none of them load, so the starter is silent and the log fills with
aaxEmitterAddBuffer errors.

This writes lengthened copies to OUT/Sounds/aax/ (a looped clip is repeated
whole so the loop stays seamless; a one-shot clip gets trailing silence), a
Cessna337-aax-sound.xml that points at them, repoints Cessna337J-sound.xml, and
gives every generated -set.xml in OUT that has no sound file of its own the new
one. The stock Cessna337 files and FG_ROOT are left untouched.
"""
import os, re, sys, wave
import xml.etree.ElementTree as ET

MIN_DATA_BYTES = 8192          # failures stop at about 4 KB; twice that for margin
PREFIX = "Aircraft/Cessna337/"


def resolve(path, c337, fgroot):
    if path.startswith(PREFIX):
        return os.path.join(c337, path[len(PREFIX):])
    return os.path.join(fgroot, path)


def lengthen(src, dst, looped):
    with wave.open(src, "rb") as w:
        p = w.getparams()
        data = w.readframes(p.nframes)
    frame = p.sampwidth * p.nchannels
    if looped:
        reps = -(-MIN_DATA_BYTES // max(len(data), 1))
        out = data * reps
    else:
        silence = (b"\x80" if p.sampwidth == 1 else b"\x00") * frame
        need = -(-(MIN_DATA_BYTES - len(data)) // frame)
        out = data + silence * max(0, need)
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with wave.open(dst, "wb") as o:
        o.setparams(p)
        o.writeframes(out)


def short_wavs(xml_text, c337, fgroot):
    """{path: looped} for every referenced WAV whose PCM data is under MIN_DATA_BYTES."""
    modes = {}
    for el in ET.fromstring(xml_text.encode("utf-8")).iter():
        pth = el.find("path")
        if pth is not None and (pth.text or "").strip().endswith(".wav"):
            looped = (el.findtext("mode") or "").strip() == "looped"
            key = pth.text.strip()
            modes[key] = modes.get(key, False) or looped
    found = {}
    for path, looped in modes.items():
        f = resolve(path, c337, fgroot)
        if not os.path.isfile(f):
            continue
        try:
            with wave.open(f, "rb") as w:
                size = w.getnframes() * w.getsampwidth() * w.getnchannels()
        except wave.Error:
            continue
        if size < MIN_DATA_BYTES:
            found[path] = looped
    return found


def new_path(path):
    return PREFIX + "Sounds/aax/" + os.path.basename(path)


def repoint(text, mapping):
    for old in mapping:
        text = text.replace("<path>%s</path>" % old, "<path>%s</path>" % new_path(old))
    return text


def main():
    c337, fgroot, out = sys.argv[1:4]
    stock = open(os.path.join(c337, "Cessna337-sound.xml"), encoding="utf-8").read()
    texts = {"Cessna337-aax-sound.xml": stock}
    jet = os.path.join(out, "Cessna337J-sound.xml")
    if os.path.isfile(jet):
        texts["Cessna337J-sound.xml"] = open(jet, encoding="utf-8").read()

    fixes = {}
    for t in texts.values():
        for path, looped in short_wavs(t, c337, fgroot).items():
            fixes[path] = fixes.get(path, False) or looped
    for path, looped in sorted(fixes.items()):
        dst = os.path.join(out, "Sounds", "aax", os.path.basename(path))
        lengthen(resolve(path, c337, fgroot), dst, looped)
        print("lengthened %-40s %s" % (path, "(looped: repeated)" if looped else "(one-shot: silence added)"))

    for name, t in texts.items():
        with open(os.path.join(out, name), "w", encoding="utf-8") as f:
            f.write(repoint(t, fixes))

    sound_tag = "\n  <sound>\n    <path>%sCessna337-aax-sound.xml</path>\n  </sound>\n" % PREFIX
    for name in sorted(os.listdir(out)):
        if not name.endswith("-set.xml"):
            continue
        p = os.path.join(out, name)
        t = open(p, encoding="utf-8").read()
        if "<sound>" in t:
            continue
        t2 = re.sub(r"(<sim>)", r"\1" + sound_tag.replace("\\", "\\\\"), t, count=1)
        if t2 != t:
            open(p, "w", encoding="utf-8").write(t2)
            print("sound file set for", name)
    real_sounds(c337, fgroot, out)


# Engine kinds per plane for the real-recording sounds (aircraft/real-sounds). Index = JSBSim engine number.
def _variant_engines():
    import build_variants as bv
    kind = {"stock": "piston", "io360a_195": "piston", "tsio360_210": "piston", "tsio360_225": "piston",
            "pt6a27_550": "turboprop", "tpe331_575": "turboprop", "electric_160kw": "none"}
    out = {}
    for v in bv.VARIANTS:
        kept = [kind[e] for e in v["engines"] if e]
        out[v["id"]] = list(enumerate(kept))
    return out


def real_sounds(c337, fgroot, out):
    """Give every 337 its own sound file built from real recordings, when the pack is installed."""
    acroot = os.path.dirname(os.path.abspath(c337))
    gen_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "real-sounds", "src")
    if not os.path.isdir(os.path.join(c337, "Sounds", "real")) or not os.path.isdir(gen_dir):
        print("real-sounds pack not installed: keeping the stock engine sounds"); return
    sys.path.insert(0, gen_dir)
    import gen_sounds as gs
    import shutil
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    # the jet loop and its credits are ours alone, kept out of the shared pack
    shutil.copy(os.path.join(here, "Sounds", "turbojet.wav"), os.path.join(c337, "Sounds", "real", "turbojet.wav"))
    shutil.copy(os.path.join(here, "SOUND-CREDITS.md"), os.path.join(c337, "Sounds", "real", "SOUND-CREDITS-UVJ.md"))
    stock = os.path.join(c337, "Cessna337-sound.xml")
    drop = ("Engine_Continental", "cranking.wav", "engstart.wav", "coughing.wav", "turbojet_fan")
    plans = {"": [(0, "piston"), (1, "piston")], "J": [(0, "piston"), (1, "turbojet")]}
    plans.update(_variant_engines())
    for name in sorted(os.listdir(out)):
        m = re.match(r"Cessna337(J?)(?:-(.+?))?(?:-UVJ)?-set\.xml$", name)
        if not m:
            continue
        key = "J" if m.group(1) else (m.group(2) or "")
        if key == "UVJ":
            key = ""
        engines = plans.get(key, plans[""])
        sname = "Cessna337%s-real-sound.xml" % ("-" + key if key else "-twin")
        sp = os.path.join(out, sname)
        if not os.path.exists(sp):
            txt = gs.sound_xml(engines, stock, PREFIX.rstrip("/"), drop, "Cessna337")
            txt, fixed = gs.lengthen_short(txt, acroot, fgroot, "Cessna337")
            open(sp, "w", encoding="utf-8").write(txt)
            print("real sounds %-34s engines %s" % (sname, engines))
        p = os.path.join(out, name)
        t = open(p, encoding="utf-8").read()
        open(p, "w", encoding="utf-8").write(gs.set_sound_path(t, PREFIX + sname))


if __name__ == "__main__":
    main()
