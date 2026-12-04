"""Team analytics travel wording (scripts/team_analytics/build_html.py; user request 2026-12-04): a travel history
line must carry the multiple-testing caveat unless its group still stands out after allowing for every group tested."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "team_analytics"))
import build_html as bh  # noqa: E402


def _g(group, d, lo, hi, n=100):
    return {"group": group, "n": n, "mean": d, "lo": lo, "hi": hi, "vs_same": d, "vs_lo": lo, "vs_hi": hi}


def _study(rows):
    return {"seasons": [2002, 2025], "by_dir_slot": rows}


def test_borderline_group_is_softened():
    """2002-25 values: west 2+ / night -2.12 (-4.2 to -0.1) is one of 12 groups and does not survive the correction."""
    rows = [_g("west 2+ / night", -2.12, -4.2, -0.1, 149), _g("east 2+ / early", -1.47, -2.7, -0.2, 558)] + \
           [_g(f"other {i}", 0.1, -1.0, 1.2) for i in range(10)]
    k, clear = bh.travel_groups_clear(_study(rows))
    assert k == 12 and clear == []
    line = bh.travel_history_line(rows[0], _study(rows))
    assert "-2.1 points" in line and "one of 12 trip types" in line and "not an edge" in line


def test_strong_group_still_stands_out():
    rows = [_g("east 2+ / early", -4.0, -5.0, -3.0)] + [_g(f"other {i}", 0.0, -1.0, 1.0) for i in range(11)]
    k, clear = bh.travel_groups_clear(_study(rows))
    assert clear == ["east 2+ / early"]
    assert "still stands out" in bh.travel_history_line(rows[0], _study(rows))
    assert bh.travel_history_line(rows[1], _study(rows)).endswith("No measurable effect.")
    rows.append(_g("west 2+ / night", -2.12, -4.2, -0.1))
    other = bh.travel_history_line(rows[-1], _study(rows))
    assert "this one is not clearly different" in other and "not an edge" in other


def test_empty_study():
    assert bh.travel_groups_clear({"by_dir_slot": []}) == (0, [])
