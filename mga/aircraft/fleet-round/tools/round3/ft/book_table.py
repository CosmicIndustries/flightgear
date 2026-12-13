#!/usr/bin/env python3
"""book_table.py [DIR]: round 3 sim-vs-book table (markdown) from the flight-test JSON lines in DIR (default
~/cosmic-fleet/round3). Each plane's row merges several runs, later files winning, so a takeoff-only re-run can
replace one figure. Book figures: MGA's packets first, then maker or spec-sheet figures (BOOK_SRC)."""
import json, os, sys

D = sys.argv[1] if len(sys.argv) > 1 else os.path.expanduser("~/cosmic-fleet/round3")
MPH = 0.868976
# plane: runs to merge, oldest first
RUNS = {
    "archer": ["ft-archer.gross1.jsonl", "ft-archer.to-centre.jsonl", "ft-archer.pre-stall2.jsonl", "ft-archer.stall2.jsonl"],
    "arrow": ["ft-arrow.gross2.jsonl", "ft-arrow.jsonl"],
    "seminole": ["ft-seminole.jsonl"],
    "decathlon": ["ft-decathlon.jsonl"],
    "citabria": ["ft-citabria.light.jsonl", "ft-citabria.jsonl"],
    "at502b": ["ft-at502b.first.jsonl", "ft-at502b.jsonl"],
    "at802": ["ft-at802.first.jsonl", "ft-at802.jsonl"],
}
# roll ft, Vy climb fpm, cruise KTAS, Vs1, Vs0 KIAS (None: not sourced)
BOOK = {
    "archer": dict(roll=1135, roc=600, ktas=125, vs1=50, vs0=45),
    "arrow": dict(roll=None, roc=831, ktas=137, vs1=60, vs0=55),
    "seminole": dict(roll=880, roc=1340, ktas=158, vs1=57, vs0=55),
    "decathlon": dict(roll=580, roc=1130, ktas=round(141 * MPH), vs1=round(57 * MPH), vs0=None),
    "citabria": dict(roll=650, roc=740, ktas=round(115 * MPH), vs1=round(52 * MPH), vs0=None),
    "at502b": dict(roll=None, roc=None, ktas=None, vs1=None, vs0=None),
    "at802": dict(roll=None, roc=None, ktas=None, vs1=None, vs0=None),
}
BOOK_SRC = {
    "archer": "MGA Archer POH packet (climb ~600 fpm at 2,000 ft, 2,550 lb; 75% cruise 125 KTAS; Vs 50, Vso 45); roll: Plane & Pilot, Archer III",
    "arrow": "MGA Arrow packet speeds; 75% cruise 137 KTAS; climb 831 fpm (spec sheets); roll not sourced",
    "seminole": "MGA Seminole packet (Vs 57, Vso 55; 162 KTAS at 75%, so about 158 at the 72% the test could reach); climb and roll: Plane & Pilot (1979, 3,800 lb)",
    "decathlon": "American Champion figures, mph converted (Wikipedia gives 1,280 fpm climb)",
    "citabria": "American Champion 7ECA figures, mph converted",
    "at502b": "no book figures found",
    "at802": "no book figures found",
}


def load(name):
    r = {}
    for f in RUNS[name]:
        p = os.path.join(D, f)
        if not os.path.exists(p):
            continue
        for line in open(p):
            try:
                j = json.loads(line)
            except ValueError:
                continue
            t = j.get("test")
            if t == "takeoff_roll" and (not j.get("ok") or abs(j.get("hdg_err", 0)) > 30):
                continue                                 # failed or ground-looped
            if t and t.startswith("stall") and not j.get("broke"):
                continue
            r[t] = j
    return r


def cell(sim, book, fmt="{:,.0f}"):
    if sim is None:
        return "not flown"
    s = fmt.format(sim)
    if book:
        s += " vs " + fmt.format(book) + " (%+d%%)" % round(100.0 * (sim - book) / book)
    return s


print("| Plane | Weight lb | Ground roll ft | Vy climb fpm | Cruise KTAS | Stall Vs1 / Vs0 KIAS |")
print("|---|---|---|---|---|---|")
for n, b in BOOK.items():
    r = load(n)
    if not r:
        continue
    to = r.get("takeoff_roll", {})
    s1 = r.get("stall_clean_vs1", {}).get("stall_kias")
    s0 = r.get("stall_landing_vs0", {}).get("stall_kias")
    st = "%s / %s" % ("-" if s1 is None else "%.0f" % s1, "-" if s0 is None else "%.0f" % s0)
    bs = "%s / %s" % (b["vs1"] or "?", b["vs0"] or "-")
    print("| %s | %s | %s | %s | %s | %s vs %s |" % (
        n, r.get("weight", {}).get("gross_lb", "?"), cell(to.get("ground_roll_ft"), b["roll"]),
        cell(r.get("climb_vy", {}).get("climb_fpm"), b["roc"]), cell(r.get("cruise", {}).get("ktas"), b["ktas"]),
        st, bs))
print()
for n, s in BOOK_SRC.items():
    print("- %s: %s" % (n, s))
