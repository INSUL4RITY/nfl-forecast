"""Site labels that depend on the clock or on which line set the pick (user, 2026-12-19, after an outside review).

1. A provisional pick's "locks <time>" label, the kickoff state and the line label change at their deadline while the
   page stays open and when a sleeping tab is shown again (web/lib/deadline.ts, web/components/useNow.ts).
2. The forecast history says which line a game's pick was taken from: the market-adjusted line in weeks 3 to 6, the
   model line (stats only) from week 7 (web/lib/pickBasis.ts).
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.skipif(shutil.which("node") is None or not (ROOT / "web" / "node_modules" / "typescript").exists(),
                    reason="needs node and web/node_modules (npm ci in web/)")
def test_clock_labels_and_history_note():
    r = subprocess.run(["node", str(ROOT / "scripts" / "check_labels.js")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 0, r.stdout + r.stderr
    assert "label checks, 0 failed" in r.stdout


def test_published_pick_basis_matches_the_history_note():
    """The note's two cases follow the published data: every pick in weeks 3 to 6 was taken from the market-adjusted
    line, every pick from week 7 from the model line (stats only)."""
    weeks = sorted((ROOT / "web" / "public" / "data" / "weeks").glob("2026-*.json"))
    if not weeks:
        pytest.skip("no exported week files")
    seen = 0
    for p in weeks:
        d = json.loads(p.read_text(encoding="utf-8"))
        for g in d["games"]:
            lp = g.get("locked_pick")
            if not lp:
                continue
            seen += 1
            assert lp.get("basis") == ("combined" if g["week"] <= 6 else "stats_only"), g["game_id"]
    assert seen > 0
