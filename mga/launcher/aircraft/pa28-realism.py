#!/usr/bin/env python3
"""Warrior (PA28-161-160) realism fixes. Usage: pa28-realism.py [PA28 aircraft dir]
Backs up both files before changing either. All source checks run before the first write.
Safe to run twice: it stops if both fixes are already installed.
"""
import os
import re
import shutil
import sys
import tempfile
import time

D = os.path.realpath(os.path.expanduser(
    sys.argv[1] if len(sys.argv) > 1 else "~/.fgfs/Aircraft/PA28"
))
FILES = ["Sounds/sound.xml", "PA28-161-160.xml"]


def read_target(name):
    path = os.path.join(D, name)
    if os.path.islink(path) or not os.path.isfile(path):
        sys.exit("required regular file missing or is a symlink: " + path)
    with open(path, encoding="utf-8") as fh:
        return path, fh.read()


def atomic_write(path, text):
    fd, tmp = tempfile.mkstemp(prefix=".pa28-realism-", dir=os.path.dirname(path))
    try:
        mode = os.stat(path).st_mode & 0o777
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def band(lo, hi, alpha):
    conditions = []
    if lo is not None:
        conditions.append(
            f"<greater-than><property>/fdm/jsbsim/fcs/flap-pos-deg</property><value>{lo}</value></greater-than>"
        )
    if hi is not None:
        conditions.append(
            f"<less-than><property>/fdm/jsbsim/fcs/flap-pos-deg</property><value>{hi}</value></less-than>"
        )
    conditions.append(
        f"<greater-than><property>/fdm/jsbsim/aero/alpha-deg</property><value>{alpha}</value></greater-than>"
    )
    return "<and>" + "".join(conditions) + "</and>"


HORN = (
    "<!-- MGA realism: horn ~7.5 kt above stall per flap setting (POH: 5-10 KIAS) -->\n"
    "\t\t\t\t\t<or>"
    + band(None, 5, 8.3)
    + band(5, 17, 8.0)
    + band(17, 32, 7.2)
    + band(32, None, 6.8)
    + "</or>"
)


def patch_sound(source):
    pattern = re.compile(
        r"<greater-than>\s*<property>/fdm/jsbsim/aero/alpha-deg</property>\s*<value>6\.3</value>\s*</greater-than>"
    )
    touchdown = "<!-- Touchdown --><!-- Needs a sound file -->"
    if len(pattern.findall(source)) != 1 or source.count(touchdown) != 1:
        raise ValueError("sound.xml is not the expected source version")
    patched = pattern.sub(lambda _: HORN, source)
    squeals = ""
    for gear, side in ((1, "left"), (2, "right")):
        squeals += f"""
\t\t<squeal>
\t\t\t<name>touchdown squeal {side}</name>
\t\t\t<mode>once</mode>
\t\t\t<path>Sounds/squeal.wav</path>
\t\t\t<condition>
\t\t\t\t<and>
\t\t\t\t\t<property>/gear/gear[{gear}]/wow</property>
\t\t\t\t\t<greater-than><property>/velocities/groundspeed-kt</property><value>25</value></greater-than>
\t\t\t\t</and>
\t\t\t</condition>
\t\t\t<volume><property>/velocities/groundspeed-kt</property><factor>0.006</factor><max>0.45</max></volume>
\t\t</squeal>
"""
    return patched.replace(
        touchdown,
        "<!-- Touchdown: MGA realism, squeal on each main wheel -->" + squeals,
        1,
    )


def patch_fuel(source):
    pattern = re.compile(r'<capacity unit="LBS">168</capacity>')
    if len(pattern.findall(source)) != 2:
        raise ValueError("PA28-161-160.xml tanks are not the expected 168 lb version")
    return pattern.sub(
        '<capacity unit="LBS">150</capacity> <!-- MGA realism: POH 25 gal, 24 usable -->\n'
        '\t\t\t<unusable-volume unit="GAL">1</unusable-volume>',
        source,
    )


def main():
    if not os.path.isdir(D):
        sys.exit("PA28 directory not found: " + D)
    targets = {name: read_target(name) for name in FILES}
    originals = {name: item[1] for name, item in targets.items()}
    sound_done = "MGA realism, squeal on each main wheel" in originals[FILES[0]]
    fuel_done = "MGA realism: POH 25 gal" in originals[FILES[1]]
    if sound_done and fuel_done:
        sys.exit("already applied, nothing changed")
    if sound_done or fuel_done:
        sys.exit("partial legacy installation detected; restore both files from the previous backup before retrying")

    # Transform and validate every target before making a backup or writing a file.
    try:
        updated = {
            FILES[0]: patch_sound(originals[FILES[0]]),
            FILES[1]: patch_fuel(originals[FILES[1]]),
        }
    except ValueError as exc:
        sys.exit(str(exc) + "; nothing changed")

    backup_dir = tempfile.mkdtemp(
        prefix="mga-backup-" + time.strftime("%Y%m%d-%H%M%S") + "-",
        dir=D,
    )
    for name, (path, _) in targets.items():
        backup = os.path.join(backup_dir, name)
        os.makedirs(os.path.dirname(backup), exist_ok=True)
        shutil.copy2(path, backup)
    print("backup:", backup_dir)

    written = []
    try:
        for name in FILES:
            atomic_write(targets[name][0], updated[name])
            written.append(name)
            print("patched", name)
    except Exception as exc:
        rollback_errors = []
        for name in reversed(written):
            try:
                atomic_write(targets[name][0], originals[name])
            except Exception as rollback_exc:
                rollback_errors.append("%s: %s" % (name, rollback_exc))
        message = "PA28 realism update failed: %s" % exc
        if rollback_errors:
            message += "; rollback incomplete, backups retained at %s: %s" % (
                backup_dir, "; ".join(rollback_errors)
            )
        else:
            message += "; earlier writes restored from memory, backup retained at %s" % backup_dir
        sys.exit(message)

    print("undo: copy the files in", backup_dir, "back over", D)


if __name__ == "__main__":
    main()
