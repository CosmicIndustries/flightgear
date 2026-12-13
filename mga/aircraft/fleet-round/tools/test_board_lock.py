#!/usr/bin/env python3
"""Static invariants for the ROCK board's FlightGear fleet-test lock protocol."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[3]
TOOLS = ROOT / "aircraft/fleet-round/tools"

RUNTIME = (
    "test_start.sh",
    "test_start2.sh",
    "test_wait_batch.sh",
    "round3/ft/ft_test.sh",
    "round3/g1000_view_test.sh",
    "round3/gear/gear_test.sh",
    "round3/g500/freeze_check.sh",
    "round3/g500/g5_check.sh",
    "round3/g500/g5_freeze.sh",
    "round3/g500/g5_only.sh",
    "round3/g500/g5_view.sh",
    "round3/g500/panel_shot.sh",
    "round3/g500/panelshot_fix.sh",
    "round3/g500/panelshot_v.sh",
    "round3/g500/reset_run.sh",
    "round3/g500/user_run.sh",
    "round3/glass_seasons_test.sh",
    "round3/r3_test.sh",
    "round3/seasons_defer_test.sh",
    "round3/seasons_test.sh",
    "round3/xpdr_test.sh",
    "round4/agtest.sh",
)

INSTALLERS = (
    "round3/apply3.sh",
    "round3/citabria_7eca.sh",
    "round3/g500/install_r3b.sh",
    "round3/g500/panel_fix.sh",
    "round3/g500/panel_fix2.sh",
    "round4/install-round4.sh",
)

def require(condition: bool, message: str) -> None:
    if not condition:
        raise SystemExit(f"FAIL: {message}")
    print(f"PASS: {message}")

all_scripts = list(TOOLS.rglob("*.sh"))
unsafe_kills = []
for script in all_scripts:
    text = script.read_text(encoding="utf-8", errors="replace")
    if "pkill -x fgfs" in text or "pkill -9 -x fgfs" in text or "killall fgfs" in text:
        unsafe_kills.append(str(script.relative_to(ROOT)))
require(not unsafe_kills, "fleet tools contain no global FlightGear kill commands")

for rel in RUNTIME:
    path = TOOLS / rel
    source = path.read_text(encoding="utf-8")
    require('LOCK_TOKEN=' in source, f"{rel} defines a unique lock owner token")
    require('noclobber' in source, f"{rel} takes the shared lock atomically")
    require('cat "$L"' in source and '"$LOCK_TOKEN"' in source,
            f"{rel} releases only its exact lock token")
    require('trap cleanup EXIT' in source, f"{rel} has exit/signal cleanup")

for rel in INSTALLERS:
    path = TOOLS / rel
    source = path.read_text(encoding="utf-8")
    require('LOCK_TOKEN=' in source and 'noclobber' in source,
            f"{rel} protects installed-aircraft writes with the shared lock")
    require('cleanup_lock()' in source and 'trap cleanup_lock EXIT' in source,
            f"{rel} releases only its own install lock")
    require('pgrep -x fgfs' in source,
            f"{rel} refuses to modify installed aircraft while FlightGear is running")

batch = (TOOLS / "test_wait_batch.sh").read_text(encoding="utf-8")
child = (TOOLS / "test_start2.sh").read_text(encoding="utf-8")
require('FGFS_BOARD_LOCK_TOKEN="$LOCK_TOKEN"' in batch,
        "batch runner passes its exact lock token to children")
require('[ "$(cat "$L" 2>/dev/null)" = "$FGFS_BOARD_LOCK_TOKEN" ]' in child,
        "batch child verifies the inherited lock token")

r3 = (TOOLS / "round3/r3_test.sh").read_text(encoding="utf-8")
apply = (TOOLS / "round3/apply3.sh").read_text(encoding="utf-8")
require('FGFS_BOARD_LOCK_TOKEN="$LOCK_TOKEN" bash $R/apply3.sh' in r3,
        "r3 test passes its exact lock token to the nested apply helper")
require('FGFS_BOARD_LOCK_TOKEN' in apply and '[ "$(cat "$L" 2>/dev/null)" = "$FGFS_BOARD_LOCK_TOKEN" ]' in apply,
        "nested apply helper verifies inherited ownership without stealing the lock")

print("Fleet board-lock static checks passed.")
