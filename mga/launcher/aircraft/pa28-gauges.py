#!/usr/bin/env python3
"""Warrior/Archer EGT and oil-temperature gauges from the JSBSim engine.
Usage: pa28-gauges.py [PA28 dir]. The original file is backed up before an
atomic replacement; repeated runs stop once the patch marker is present.
"""
import os
import shutil
import sys
import tempfile
import time

D = os.path.realpath(os.path.expanduser(
    sys.argv[1] if len(sys.argv) > 1 else "~/.fgfs/Aircraft/PA28"
))
REL = "Systems/libraries.xml"
PATH = os.path.join(D, REL)
MARK = "MGA realism: real engine"
OLD = [
    ("<input>/fdm/jsbsim/fcs/egt-switch</input>", "<input>/engines/engine[0]/egt-degf</input>"),
    ("<input>/fdm/jsbsim/fcs/oil-temp-switch</input>", "<input>/engines/engine[0]/oil-temperature-degf</input>"),
]


def atomic_write(path, text):
    fd, tmp = tempfile.mkstemp(prefix=".pa28-gauges-", dir=os.path.dirname(path))
    try:
        mode = os.stat(path).st_mode & 0o777
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def main():
    if os.path.islink(PATH) or not os.path.isfile(PATH):
        sys.exit("required regular file missing or is a symlink: " + PATH)
    with open(PATH, encoding="utf-8") as fh:
        original = fh.read()
    if MARK in original:
        sys.exit("already applied, nothing changed")

    updated = original
    for before, after in OLD:
        if updated.count(before) != 1:
            sys.exit("%s is not the expected source version; nothing changed" % REL)
        updated = updated.replace(
            before,
            after + " <!-- MGA realism: real engine value, was the fixed ramp -->",
            1,
        )

    backup_dir = tempfile.mkdtemp(
        prefix="mga-backup-" + time.strftime("%Y%m%d-%H%M%S") + "-",
        dir=D,
    )
    backup = os.path.join(backup_dir, REL)
    os.makedirs(os.path.dirname(backup), exist_ok=True)
    shutil.copy2(PATH, backup)
    try:
        atomic_write(PATH, updated)
    except Exception as exc:
        sys.exit("PA28 gauge patch failed: %s; original retained at %s" % (exc, backup))
    print("backup:", backup)
    print("patched", REL)


if __name__ == "__main__":
    main()
