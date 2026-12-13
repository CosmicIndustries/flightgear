#!/usr/bin/env python3
"""Validate unified-diff hunk counts in the bundled FlightGear/SimGear patch stack."""
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
PATCHES = (
    ROOT / "flightgear-mga-on-2024.1.7.patch",
    ROOT / "simgear-mga-on-2024.1.7.patch",
)
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
checked = 0
errors = []

for patch in PATCHES:
    lines = patch.read_text(encoding="utf-8").splitlines()
    for index, header in enumerate(lines):
        match = HUNK.match(header)
        if not match:
            continue
        checked += 1
        old_count = 0
        new_count = 0
        for line in lines[index + 1:]:
            if line.startswith("@@ ") or line.startswith("diff --git "):
                break
            if line.startswith(" ") or line.startswith("-"):
                old_count += 1
            if line.startswith(" ") or line.startswith("+"):
                new_count += 1
        declared_old = int(match.group(2) or 1)
        declared_new = int(match.group(4) or 1)
        if (old_count, new_count) != (declared_old, declared_new):
            errors.append(
                f"{patch.name}:{index + 1}: {header!r}; "
                f"declared old/new={declared_old}/{declared_new}, "
                f"actual={old_count}/{new_count}"
            )

if errors:
    print("\n".join(errors), file=sys.stderr)
    raise SystemExit(1)

print(f"PASS: {checked} unified-diff hunks have consistent line counts.")
