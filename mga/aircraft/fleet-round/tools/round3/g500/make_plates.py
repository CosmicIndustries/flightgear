#!/usr/bin/env python3
"""Flat sub-panel plates for the PA28 glass panels (Cosmic Industries fleet round 3, 2026-12-05): a dark grey
rectangle in the y/z plane, facing the pilot, that covers the old six-pack and VOR holes between the two Garmin
screens so the G5, the audio panel or the small trainer gauges sit on a clean face. Origin at the plate centre.
Usage: make_plates.py OUTDIR"""
import os, sys

out = sys.argv[1]
PLATES = {
    "tx-plate.ac": (0.168, 0.160),       # Archer TX: between the 85% PFD and MFD, edges tucked 5 mm under both bezels
    "trainer-plate.ac": (0.218, 0.152),  # Archer trainer: between the 78% PFD and MFD, edges under both bezels
}
for fn, (w, h) in PLATES.items():
    y0, y1, z0, z1 = -w / 2, w / 2, -h / 2, h / 2
    # AC3D frame: x = FG x (aft), y = FG z (up), z = -FG y (FG y is right)
    verts = [(0.0, z0, -y0), (0.0, z0, -y1), (0.0, z1, -y1), (0.0, z1, -y0)]
    with open(os.path.join(out, fn), "w") as f:
        f.write("AC3Db\n")
        f.write('MATERIAL "subpanel" rgb 0.13 0.13 0.14  amb 0.13 0.13 0.14  emis 0 0 0  spec 0.08 0.08 0.08  shi 16  trans 0\n')
        f.write("OBJECT world\nkids 1\nOBJECT poly\nname \"CosmicSubPanel\"\n")
        f.write("numvert 4\n")
        for v in verts:
            f.write("%.5f %.5f %.5f\n" % v)
        f.write("numsurf 1\nSURF 0x20\nmat 0\nrefs 4\n")
        for i, (u, v) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
            f.write("%d %d %d\n" % (i, u, v))
        f.write("kids 0\n")
    print("wrote", fn, w, "x", h, "m")
