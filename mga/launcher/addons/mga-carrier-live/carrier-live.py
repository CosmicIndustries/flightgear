#!/usr/bin/env python3
# carrier-live.py (mga-carrier-live add-on, fgfs-mga): puts FlightGear's Nimitz, as "USS Nimitz", in the area the
# USNI News Fleet and Marine Tracker last gave for the real USS Nimitz, and writes that ship as a scenario.
# Usage: carrier-live.py NIMITZ_DEMO_XML OUT_SCENARIO AREA_FILE DRY(0|1) NAME   -> prints "lat lon|area|date"
import datetime, html, os, re, sys, tempfile, time, urllib.request, xml.etree.ElementTree as ET
src, out, cache, dry, name = sys.argv[1:6]

def valid_date(value):
    try:
        parsed = datetime.date.fromisoformat(value)
        return parsed.isoformat() == value
    except (TypeError, ValueError):
        return False


def atomic_write(path, text):
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".carrier-live-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)

# A spot in open water for each area the tracker names, most specific first.
AREAS = [("north arabian sea", 22.0, 62.0), ("arabian sea", 16.0, 63.0), ("gulf of oman", 24.5, 58.5),
  ("arabian gulf", 27.0, 51.5), ("persian gulf", 27.0, 51.5), ("gulf of aden", 12.8, 47.5), ("red sea", 20.0, 38.5),
  ("eastern mediterranean", 34.0, 30.0), ("adriatic", 42.5, 16.0), ("ionian sea", 37.5, 19.0), ("mediterranean", 37.0, 16.0),
  ("north sea", 56.0, 3.0), ("norwegian sea", 68.0, 8.0), ("baltic", 56.0, 18.5), ("caribbean", 15.0, -70.0),
  ("gulf of mexico", 26.0, -90.0), ("virginia capes", 36.8, -74.8), ("western atlantic", 36.8, -74.8),
  ("off florida", 30.3, -80.6), ("eastern atlantic", 40.0, -20.0), ("north atlantic", 50.0, -30.0), ("atlantic", 36.8, -70.0),
  ("indian ocean", -5.0, 75.0), ("south china sea", 14.0, 115.0), ("east china sea", 28.0, 126.0), ("sea of japan", 39.0, 134.0),
  ("philippine sea", 20.0, 130.0), ("western pacific", 20.0, 140.0), ("eastern pacific", 30.0, -125.0),
  ("southern california", 32.4, -118.5), ("hawaii", 20.8, -158.3), ("pacific", 30.0, -140.0)]
# In port: the open sea off the harbour mouth, since a carrier at the pier doesn't launch jets.
PORTS = [("norfolk", 36.95, -75.6), ("newport news", 36.95, -75.6), ("san diego", 32.55, -117.5), ("north island", 32.55, -117.5),
  ("bremerton", 47.9, -125.3), ("everett", 47.9, -125.3), ("puget sound", 47.9, -125.3), ("yokosuka", 34.6, 139.8),
  ("pearl harbor", 20.8, -158.3)]
# USNI News's pages turn scripts away, but its news feed doesn't. The newest of these wins: the built-in area
# below, the area file ("AREA|YYYY-MM-DD", e.g. "Arabian Sea|2027-01-04", AREA as the tracker words it: a sea,
# an ocean or a home port), and the latest tracker in the feed.
best = {"lat": 36.8, "lon": -74.8, "area": "Western Atlantic", "date": "2026-12-07"}  # Dec. 7, 2026: "underway in the Western Atlantic"
try:
    with open(cache, encoding="utf-8") as fh:
        area, date = fh.read().strip().split("|", 1)
    low = area.strip().lower()
    date = date.strip()
    hit = next((a for a in AREAS if a[0] in low), None) or next((p for p in PORTS if p[0] in low), None)
    if hit and valid_date(date) and date >= best["date"]:
        best = {"lat": hit[1], "lon": hit[2], "area": area.strip(), "date": date}
except Exception:
    pass
# Newer still: the latest tracker in USNI News's own news feed (RSS), read at most once a day. Only the
# sentence that names the Nimitz is read, and only an area from the tables above is taken from it.
feedcache = os.path.expanduser("~/.cache/fgfs-mga/carrier-feed.txt")
try:
    fresh = time.time() - os.path.getmtime(feedcache) < 24 * 3600
except OSError:
    fresh = False
if not fresh and dry != "1":
    # Both feeds, newest tracker of all: the fleet-tracker category's feed can lag the main one by weeks.
    items = []
    for url in ("https://news.usni.org/feed", "https://news.usni.org/category/fleet-tracker/feed"):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "fgfs-mga (FlightGear launcher)"})
            with urllib.request.urlopen(req, timeout=10) as response:
                rss = response.read(4000000).decode("utf-8", "replace")
        except Exception:
            continue
        for i in re.findall(r"(?s)<item>.*?</item>", rss):
            m = re.search(r"<link>[^<]*/(\d{4})/(\d\d)/(\d\d)/usni-news-fleet-and-marine-tracker", i)
            if m: items.append(("-".join(m.groups()), i))
    for d, item in sorted(items, key=lambda t: t[0], reverse=True)[:1]:
        m = re.search(r"/(\d{4})/(\d\d)/(\d\d)/", item)
        body = item.replace("<![CDATA[", " ").replace("]]>", " ")
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", html.unescape(body))))
        for s in re.split(r"(?<=[.!?])\s+", text):
            if not re.search(r"USS Nimitz|Nimitz \(CVN-68\)", s): continue
            low = s.lower()
            hit = next((a for a in AREAS if a[0] in low), None) or next((p for p in PORTS if p[0] in low), None)
            if hit:
                os.makedirs(os.path.dirname(feedcache), exist_ok=True)
                atomic_write(feedcache, "%s|%s\n" % (hit[0].title(), d))
                break
        break
try:
    with open(feedcache, encoding="utf-8") as fh:
        area, date = fh.read().strip().split("|", 1)
    hit = next((a for a in AREAS if a[0] == area.lower()), None) or next((p for p in PORTS if p[0] == area.lower()), None)
    if hit and valid_date(date) and date > best["date"]:
        best = {"lat": hit[1], "lon": hit[2], "area": area, "date": date}
except Exception:
    pass
if dry != "1":
    with open(src, encoding="utf-8") as fh:
        source_xml = fh.read()
    matches = [entry for entry in re.findall(r"(?s)<entry>.*?</entry>", source_xml)
               if "<name>Nimitz</name>" in entry]
    if len(matches) != 1:
        raise SystemExit("expected exactly one Nimitz entry in " + src)
    e = matches[0]
    e = e.replace("<name>Nimitz</name>", "<name>%s</name>" % html.escape(name, quote=False), 1)
    e, nlat = re.subn(r"<latitude>[^<]*</latitude>", "<latitude>%.4f</latitude>" % best["lat"], e, count=1)
    e, nlon = re.subn(r"<longitude>[^<]*</longitude>", "<longitude>%.4f</longitude>" % best["lon"], e, count=1)
    e, ndesc = re.subn(r"(?s)<description>.*?</description>",
                       "<description>USS Nimitz CVN-68, %s (USNI News, %s)</description>"
                       % (html.escape(best["area"]), best["date"]), e, count=1)
    if (nlat, nlon, ndesc) != (1, 1, 1):
        raise SystemExit("Nimitz entry is missing a unique latitude, longitude, or description field")
    output = (
        '<?xml version="1.0"?>\n'
        '<!-- Written by fgfs-mga from the USNI News Fleet Tracker; a rough area, not the ship\'s real-time position. -->\n'
        '<PropertyList><scenario>\n'
        '<name>Carrier: CVN-68 - USS Nimitz, live area (%s)</name>\n'
        '<description>USS Nimitz in the area USNI News last reported: %s, %s.</description>\n'
        '%s\n'
        '</scenario></PropertyList>\n'
        % (html.escape(best["area"]), html.escape(best["area"]), best["date"], e)
    )
    try:
        ET.fromstring(output)
    except ET.ParseError as exc:
        raise SystemExit("generated carrier scenario is not valid XML: %s" % exc)
    atomic_write(out, output)
print("%.2f %.2f|%s|%s" % (best["lat"], best["lon"], best["area"], best["date"]))
