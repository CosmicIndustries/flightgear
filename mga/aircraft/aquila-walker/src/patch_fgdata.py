#!/usr/bin/env python3
"""Add the Aquila flight suit to FlightGear's shared walker files.

usage: patch_fgdata.py STAGE_DIR FGROOT BACKUP_DIR [--undo]

Existing destination assets are backed up before replacement. Undo restores
pre-existing assets and removes only files first created by this installer.
"""
import json
import os
import shutil
import sys
import tempfile

MARK = "<!-- aquila-walker outfit5 -->"
MARK_H = "<!-- aquila-walker headgear4 -->"
MANIFEST = "aquila-walker-fgdata-manifest.json"
OURS = [
    "outfit/aquila-flightsuit-m.xml",
    "outfit/aquila-flightsuit-f.xml",
    "outfit/aquila-flightsuit-m.png",
    "outfit/aquila-flightsuit-f.png",
    "outfit/aquila-flightsuit-m.ac",
    "outfit/aquila-flightsuit-f.ac",
    "Themes/Waldo_aquila.xml",
    "Themes/Amelia_aquila.xml",
    "Themes/Waldo_aquila_jet.xml",
    "Themes/Amelia_aquila_jet.xml",
    "equipment/aquila-helmet.ac",
    "equipment/aquila-helmet.png",
    "equipment/aquila-helmet.xml",
]


def read(path, encoding="utf-8"):
    with open(path, encoding=encoding) as fh:
        return fh.read()


def write(path, text, encoding="utf-8"):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding=encoding) as fh:
        fh.write(text)


def save_manifest(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".aquila-manifest-", dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2, sort_keys=True)
            fh.write("\n")
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def validate_manifest(state):
    if state.get("schema") != 1 or state.get("asset_files") != OURS:
        raise SystemExit("ERROR: invalid or incompatible Aquila FGData install manifest")
    created = state.get("created_files", [])
    replaced = state.get("replaced_files", [])
    if (len(set(created)) != len(created) or len(set(replaced)) != len(replaced)
            or set(created) & set(replaced)
            or not set(created + replaced).issubset(OURS)):
        raise SystemExit("ERROR: manifest contains invalid asset ownership records")


def main():
    if len(sys.argv) < 4:
        raise SystemExit("usage: patch_fgdata.py STAGE_DIR FGROOT BACKUP_DIR [--undo]")
    stage, fgroot, backup = sys.argv[1:4]
    undo = "--undo" in sys.argv
    home = os.path.join(fgroot, "Aircraft/Generic/Human")
    models = os.path.join(home, "Models")
    inc = os.path.join(models, "walker-inc.xml")
    wlk = os.path.join(models, "walker.xml")
    nas = os.path.join(home, "Nasal/walk.nas")
    stage_models = os.path.join(stage, "Aircraft/Generic/Human/Models")
    manifest_path = os.path.join(backup, MANIFEST)
    backup_models = os.path.join(backup, "fgdata/Aircraft/Generic/Human/Models")
    backup_nas = os.path.join(backup, "fgdata/Aircraft/Generic/Human/Nasal/walk.nas")

    shared_backup_map = {
        "walker-inc.xml": os.path.join(backup_models, "walker-inc.xml"),
        "walker.xml": os.path.join(backup_models, "walker.xml"),
        "Nasal/walk.nas": backup_nas,
    }

    if undo:
        if not os.path.isfile(manifest_path):
            print("no Aquila FGData install manifest; nothing removed")
            return
        with open(manifest_path, encoding="utf-8") as fh:
            state = json.load(fh)
        validate_manifest(state)
        shared = state.get("shared_backups", [])
        replaced = state.get("replaced_files", [])
        missing = [key for key in shared if not os.path.isfile(shared_backup_map[key])]
        missing += [rel for rel in replaced if not os.path.isfile(os.path.join(backup_models, rel))]
        if missing:
            raise SystemExit("ERROR: missing recovery backup(s); no files changed: " + ", ".join(missing))

        # Restore first; only after all backup sources have been validated do
        # we remove installer-created files.
        for key in shared:
            target = nas if key == "Nasal/walk.nas" else os.path.join(models, key)
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(shared_backup_map[key], target)
            print("restored", key)
        for rel in replaced:
            shutil.copy2(os.path.join(backup_models, rel), os.path.join(models, rel))
            print("restored pre-existing", rel)
        for rel in state.get("created_files", []):
            target = os.path.join(models, rel)
            if os.path.isfile(target) or os.path.islink(target):
                os.remove(target)
                print("removed", rel)
        os.remove(manifest_path)
        print("Aquila FGData patch undone")
        return

    # Preflight every dependency and insertion point before modifying fgdata.
    for path in (inc, wlk, nas,
                 os.path.join(models, "outfit/flightsuit-m.ac"),
                 os.path.join(models, "outfit/flightsuit-f.ac")):
        if not os.path.isfile(path):
            raise SystemExit("ERROR: required FlightGear file missing: " + path)
    for rel in OURS:
        if rel.startswith("outfit/") and rel.endswith(".ac"):
            continue  # generated from the stock suit meshes below
        source = os.path.join(stage_models, rel)
        if not os.path.isfile(source):
            raise SystemExit("ERROR: staged Aquila asset missing: " + source)

    if os.path.isfile(manifest_path):
        with open(manifest_path, encoding="utf-8") as fh:
            state = json.load(fh)
        validate_manifest(state)
        shared = state.get("shared_backups", [])
        missing = [key for key in shared if not os.path.isfile(shared_backup_map[key])]
        missing += [rel for rel in state["replaced_files"]
                    if not os.path.isfile(os.path.join(backup_models, rel))]
        if missing:
            raise SystemExit("ERROR: missing recovery backup(s); refusing update: " + ", ".join(missing))
        owned = set(state["created_files"]) | set(state["replaced_files"])
        unowned_collisions = [rel for rel in OURS
                              if rel not in owned and os.path.lexists(os.path.join(models, rel))]
        if unowned_collisions:
            raise SystemExit("ERROR: new destination collision(s); refusing to overwrite: " +
                             ", ".join(unowned_collisions))
    else:
        inc_text, wlk_text, nas_text = read(inc), read(wlk), read(nas)
        if MARK in inc_text or MARK_H in inc_text or MARK in wlk_text:
            raise SystemExit("ERROR: Aquila markers exist without an install manifest; refusing to guess ownership")
        if "<outfit4>Aircraft/Generic/Human/Models/outfit/coat-m.xml</outfit4>" not in inc_text:
            raise SystemExit("ERROR: walker-inc.xml outfit4 anchor not found")
        if "<!-- Outfits -->" not in inc_text:
            raise SystemExit("ERROR: walker-inc.xml Outfits anchor not found")
        if "  <object-name>headgear3</object-name>\n </animation>" not in inc_text:
            raise SystemExit("ERROR: walker-inc.xml headgear anchor not found")
        if "<!-- Eyewear -->" not in inc_text:
            raise SystemExit("ERROR: walker-inc.xml Eyewear anchor not found")
        if "<outfit3>Aircraft/Generic/Human/Models/outfit/airliner-f.xml</outfit3>" not in wlk_text:
            raise SystemExit("ERROR: walker.xml female outfit anchor not found")

        created, replaced = [], []
        for rel in OURS:
            target = os.path.join(models, rel)
            if os.path.lexists(target):
                if os.path.islink(target) or not os.path.isfile(target):
                    raise SystemExit("ERROR: refusing non-regular destination asset: " + target)
                replaced.append(rel)
            else:
                created.append(rel)

        shared = ["walker-inc.xml", "walker.xml"]
        old_walker_velocity = 'var c_airspeed_mps = getprop("velocities/airspeed-kt") * 0.51444444;'
        if old_walker_velocity in nas_text:
            shared.append("Nasal/walk.nas")

        # Snapshot all shared and replaced files before publishing ownership.
        os.makedirs(backup_models, exist_ok=True)
        shutil.copy2(inc, os.path.join(backup_models, "walker-inc.xml"))
        shutil.copy2(wlk, os.path.join(backup_models, "walker.xml"))
        for rel in replaced:
            target_backup = os.path.join(backup_models, rel)
            os.makedirs(os.path.dirname(target_backup), exist_ok=True)
            shutil.copy2(os.path.join(models, rel), target_backup)
        if "Nasal/walk.nas" in shared:
            os.makedirs(os.path.dirname(backup_nas), exist_ok=True)
            shutil.copy2(nas, backup_nas)

        state = {
            "schema": 1,
            "asset_files": OURS,
            "created_files": created,
            "replaced_files": replaced,
            "shared_backups": shared,
        }
        save_manifest(manifest_path, state)

    # The manifest proves ownership and retains the first copies of replaced
    # files across repeated installation runs.
    for rel in OURS:
        if rel.startswith("outfit/") and rel.endswith(".ac"):
            continue
        src = os.path.join(stage_models, rel)
        dst = os.path.join(models, rel)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        shutil.copy2(src, dst)

    for gender in ("m", "f"):
        source = os.path.join(models, f"outfit/flightsuit-{gender}.ac")
        target = os.path.join(models, f"outfit/aquila-flightsuit-{gender}.ac")
        mesh = read(source, encoding="latin-1")
        count = mesh.count('texture "flightsuit.png"')
        mesh = mesh.replace('texture "flightsuit.png"', f'texture "aquila-flightsuit-{gender}.png"')
        write(target, mesh, encoding="latin-1")
        print(f"aquila-flightsuit-{gender}.ac: {count} textures pointed at aquila-flightsuit-{gender}.png")

    inc_text, wlk_text = read(inc), read(wlk)
    if MARK not in inc_text:
        anchor = "<outfit4>Aircraft/Generic/Human/Models/outfit/coat-m.xml</outfit4>"
        inc_text = inc_text.replace(anchor, anchor + "\n\t\t" + MARK +
                                    "\n\t\t<outfit5>Aircraft/Generic/Human/Models/outfit/aquila-flightsuit-m.xml</outfit5>", 1)
        anchor = "<!-- Outfits -->"
        block = ("<!-- Outfits -->\n\n\t" + MARK + "\n\t<model>\n  <path alias=\"../../models/outfit5\"/>\n"
                 "\t\t<name>outfit5</name>\n\t</model>\n <animation>\n  <type>select</type>\n"
                 "  <object-name>outfit5</object-name>\n  <condition>\n   <equals>\n"
                 "\t\t<property alias=\"../../../../appearence-props/outfit\"/>\n    <value>5</value>\n"
                 "   </equals>\n  </condition>\n </animation>\n")
        inc_text = inc_text.replace(anchor, block, 1)
    if MARK_H not in inc_text:
        anchor = "  <object-name>headgear3</object-name>\n </animation>"
        inc_text = inc_text.replace(anchor, "  <object-name>headgear3</object-name>\n  <object-name>headgear4</object-name>\n </animation>", 1)
        anchor = "<!-- Eyewear -->"
        block = ("\t" + MARK_H + "\n\t<model>\n\t\t<path>Aircraft/Generic/Human/Models/equipment/aquila-helmet.xml</path>\n"
                 "\t\t<name>headgear4</name>\n\t</model>\n <animation>\n  <type>select</type>\n  <object-name>headgear4</object-name>\n"
                 "  <condition>\n   <equals>\n\t\t<property alias=\"../../../../appearence-props/headgear\"/>\n    <value>4</value>\n"
                 "   </equals>\n  </condition>\n </animation>\n\n")
        inc_text = inc_text.replace(anchor, block + anchor, 1)
    if MARK not in wlk_text:
        anchor = "<outfit3>Aircraft/Generic/Human/Models/outfit/airliner-f.xml</outfit3>"
        wlk_text = wlk_text.replace(anchor, anchor + "\n\t\t" + MARK +
                                    "\n\t\t<outfit5>Aircraft/Generic/Human/Models/outfit/aquila-flightsuit-f.xml</outfit5>", 1)

    write(inc, inc_text)
    write(wlk, wlk_text)
    nas_text = read(nas)
    old = 'var c_airspeed_mps = getprop("velocities/airspeed-kt") * 0.51444444;'
    new = 'var c_airspeed_mps = getprop("velocities/groundspeed-kt") * 0.51444444;  # aquila-walker: momentum over the ground'
    if old in nas_text:
        write(nas, nas_text.replace(old, new, 1))
    print("Aquila FGData patch installed")


if __name__ == "__main__":
    main()
