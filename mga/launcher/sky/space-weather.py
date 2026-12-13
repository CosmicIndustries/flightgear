#!/usr/bin/env python3
"""space-weather.py CACHE_DIR SUN_PNG_TEMPLATE OUT_SUN_PNG: fetch live space weather for fgfs-mga's sky.
Prints FlightGear --prop options on stdout (nothing when no data). Everything is optional: offline it
falls back to a cache under 6 hours old, then to nothing (no aurora, FlightGear's own sun texture).
 - Planetary Kp, observed, 3-hourly: NOAA SWPC services.swpc.noaa.gov (public domain).
 - Sun in visible light with today's sunspots: NASA SDO HMI intensitygram (public domain), turned
   into a sun texture the same size and shape as FlightGear's own sun.png."""
import json, os, sys, time, urllib.request, pathlib, tempfile
cache = pathlib.Path(sys.argv[1]); cache.mkdir(parents=True, exist_ok=True)
KP_URL = "https://services.swpc.noaa.gov/products/noaa-planetary-k-index.json"
SUN_URL = "https://sdo.gsfc.nasa.gov/assets/img/latest/latest_1024_HMIIC.jpg"
MAX_DOWNLOAD_BYTES = 8 * 1024 * 1024


def validate_kp_payload(data):
    rows = json.loads(data.decode('utf-8'))
    if not isinstance(rows, list) or not rows:
        raise ValueError('Kp response is not a non-empty row list')
    if isinstance(rows[0], list):
        keys = rows[0]
        rows = [dict(zip(keys, row)) for row in rows[1:] if isinstance(row, list)]
    if not rows or not isinstance(rows[-1], dict):
        raise ValueError('Kp response has no data row')
    last = rows[-1]
    kp = float(last.get('Kp', last.get('kp_index', last.get('kp'))))
    if not 0.0 <= kp <= 9.0:
        raise ValueError('Kp value is outside the 0..9 range')


def validate_sun_payload(data):
    from io import BytesIO
    from PIL import Image
    with Image.open(BytesIO(data)) as image:
        if image.format != 'JPEG':
            raise ValueError('solar image response is not JPEG')
        image.verify()

def get(url, path, max_age, validator=None):
    p = cache / path
    if p.is_file() and time.time() - p.stat().st_mtime < max_age:
        return p
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "fgfs-mga"})
        with urllib.request.urlopen(req, timeout=6) as response:
            data = response.read(MAX_DOWNLOAD_BYTES + 1)
        if len(data) > MAX_DOWNLOAD_BYTES:
            raise ValueError("response exceeds the 8 MiB cache limit")
        if validator is not None:
            validator(data)
        fd, tmp = tempfile.mkstemp(prefix="." + p.name + "-", dir=cache)
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            os.replace(tmp, p)
        finally:
            if os.path.exists(tmp):
                os.remove(tmp)
        return p
    except Exception as e:
        print(f"space-weather: {url.split('/')[2]} not reached ({e.__class__.__name__})", file=sys.stderr)
        return p if p.is_file() and time.time() - p.stat().st_mtime < 6 * 3600 else None
out = []
p = get(KP_URL, "kp.json", 20 * 60, validate_kp_payload)
if p:
    try:
        rows = json.loads(p.read_text())
        if rows and isinstance(rows[0], list):          # old format: header row then lists
            keys = rows[0]; rows = [dict(zip(keys, r)) for r in rows[1:]]
        last = rows[-1]
        kp = float(last.get("Kp", last.get("kp_index", last.get("kp"))))
        out += [f"--prop:/environment/mga-space-weather/kp={kp:.2f}",
                f"--prop:/environment/mga-space-weather/kp-time={last.get('time_tag', '')}".replace(" ", "T")]
    except Exception as e:
        print(f"space-weather: Kp data not understood ({e})", file=sys.stderr)
        # A malformed fresh cache must not mask the next network fetch.
        try:
            if p.is_file():
                p.unlink()
        except OSError:
            pass
if len(sys.argv) > 3:
    s = get(SUN_URL, "sun-hmi.jpg", 6 * 3600, validate_sun_payload)
    if s:
        try:
            from PIL import Image, ImageOps
            import numpy as np
            tpl = Image.open(sys.argv[2]).convert("RGBA")
            ta = np.asarray(tpl)[:, :, 3].astype(float)
            ys, xs = np.nonzero(ta > 128); ty0, ty1, tx0, tx1 = ys.min(), ys.max(), xs.min(), xs.max()
            g = np.asarray(ImageOps.grayscale(Image.open(s))).astype(float)
            h, w = g.shape
            yy, xx = np.mgrid[0:h, 0:w]
            core = g[(yy - h / 2) ** 2 + (xx - w / 2) ** 2 < (0.3 * w) ** 2]
            disc = g > 0.25 * np.percentile(core, 90)
            ys, xs = np.nonzero(disc); cy, cx = (ys.min() + ys.max()) / 2, (xs.min() + xs.max()) / 2
            r = max(ys.max() - ys.min(), xs.max() - xs.min()) / 2
            crop = Image.fromarray(g.clip(0, 255).astype("uint8")).crop((int(cx - r), int(cy - r), int(cx + r), int(cy + r)))
            crop = np.asarray(crop.resize((tx1 - tx0 + 1, ty1 - ty0 + 1), Image.LANCZOS)).astype(float)
            crop = (crop / np.percentile(crop, 99.5)).clip(0, 1)   # quiet photosphere at disc centre = white
            hh, ww = crop.shape
            yy, xx = np.mgrid[0:hh, 0:ww]
            rr = np.hypot((yy - (hh - 1) / 2) / (hh / 2), (xx - (ww - 1) / 2) / (ww / 2))
            limb = float(np.median(crop[(rr > 0.84) & (rr < 0.91)]))
            crop[rr >= 0.91] = limb          # the outermost ring of the SDO crop holds black sky; FlightGear's soft edge ends the disc
            crop = crop ** 0.5               # a screen can't show how bright the sun is: lift the disc toward white
            limb = limb ** 0.5               #   (spots, around 0.2-0.4 of the surface, still show as 0.45-0.65)
            rgb = np.full((tpl.height, tpl.width), limb)
            rgb[ty0:ty1 + 1, tx0:tx1 + 1] = crop
            o = np.asarray(tpl).copy()
            # FlightGear's own sun.png has a ragged, spiky alpha edge that its dark edge colour hid; a
            # photographed disc needs a clean round edge (1.5 px soft) on the same size and centre.
            cy0, cx0, rad = (ty0 + ty1) / 2, (tx0 + tx1) / 2, (ty1 - ty0 + tx1 - tx0 + 2) / 4
            yy, xx = np.mgrid[0:tpl.height, 0:tpl.width]
            o[:, :, 3] = (255 * np.clip((rad - np.hypot(yy - cy0, xx - cx0)) / 1.5 + 0.5, 0, 1)).astype("uint8")
            tint = np.asarray(tpl)[int((ty0 + ty1) / 2), int((tx0 + tx1) / 2), :3] / 255.0   # FlightGear's own disc colour
            for c in range(3):                    # its rgb is black at the ragged edge, so only the centre colour is kept
                o[:, :, c] = (255 * rgb * tint[c]).clip(0, 255).astype("uint8")
            dst = pathlib.Path(sys.argv[3])
            dst.parent.mkdir(parents=True, exist_ok=True)
            fd, tmp = tempfile.mkstemp(prefix=".sun-new-", suffix=".png", dir=dst.parent)
            os.close(fd)
            try:
                Image.fromarray(o, "RGBA").save(tmp)
                os.replace(tmp, dst)              # replaces the link to FlightGear's sun.png, never writes through it
            finally:
                if os.path.exists(tmp):
                    os.remove(tmp)
            out.append(f"--prop:/environment/mga-space-weather/sun-image-time={time.strftime('%Y-%m-%dT%H:%M', time.gmtime(s.stat().st_mtime))}")
        except Exception as e:
            print(f"space-weather: sun image not used ({e})", file=sys.stderr)
print(" ".join(out))
