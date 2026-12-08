"""Team analytics page additions (2026-12-08): freshness line, trajectories, 'What predicts' figures."""
import math
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts" / "team_analytics"))
import page_extras as px  # noqa: E402


def test_freshness_names_the_weeks_and_times():
    f = px.freshness({"through_week": 12, "games": 179, "generated_utc": "2026-12-02T20:06:56+00:00",
                      "status_refreshed_utc": "2026-12-05T01:50:20+00:00"})
    assert f == {"through_week": 12, "preview_week": 13, "games": 179,
                 "built_utc": "2026-12-02T20:06:56+00:00", "status_utc": "2026-12-05T01:50:20+00:00"}
    # no status refresh yet: falls back to the build time
    assert px.freshness({"through_week": 3, "games": 48, "generated_utc": "x"})["status_utc"] == "x"


def _games():
    rows = []
    for w, (a_off, a_def) in enumerate([(0.10, 0.00), (0.30, -0.10), (0.20, 0.10)], start=1):
        rows.append({"team": "AAA", "opp": "BBB", "week": w, "off_epa_play": a_off, "def_epa_play": a_def})
        rows.append({"team": "BBB", "opp": "AAA", "week": w, "off_epa_play": a_def, "def_epa_play": a_off})
    return pd.DataFrame(rows)


def test_trajectories_adjust_for_the_opponent_and_size_the_band():
    T = pd.DataFrame({"off_adj_epa": [0.25, 0.05], "def_adj_epa": [0.10, 0.15]}, index=["AAA", "BBB"])
    tr = px.trajectories(_games(), T, league_epa=0.05, window=4)
    a = tr["teams"]["AAA"]
    # AAA offence in week 1: 0.10 minus BBB's defensive effect (0.15 - 0.05)
    assert a[0]["off"] == pytest.approx(0.0)
    # AAA defence in week 2: -0.10 minus BBB's offensive effect (0.05 - 0.05)
    assert a[1]["def"] == pytest.approx(-0.10)
    assert [g["w"] for g in a] == [1, 2, 3]
    # band = 1.96 * pooled within-team SD / sqrt(window)
    assert tr["band"]["off"] == pytest.approx(round(1.96 * tr["sd"]["off"] / math.sqrt(4), 4), abs=1e-4)
    # each team's games around its own mean: AAA offence adj 0.0, 0.2, 0.1 -> SD 0.1; BBB likewise
    assert tr["sd"]["off"] == pytest.approx(0.1, abs=1e-3)


def test_predicts_reads_existing_backtests_only():
    meta = {"through_week": 12, "history_seasons": [2021, 2025],
            "calibration": {"factors": {"epa_db": 0.9, "rz_td": 0.07}, "fitted_on": [2021, 2025], "team_games": 1916,
                            "improved": 17, "measures": 17,
                            "edges": {"notable_cases": 888, "notable_right": 0.67, "small_cases": 4763, "small_right": 0.53,
                                      "notable_by_measure": {"epa_db": {"cases": 355, "right": 0.66}}}},
            "composite_off": {"r2": 0.33, "n": 160}, "composite_def": {"r2": 0.10},
            "prior_off": {"slope": 0.41, "pairs": 128}, "prior_def": {"slope": 0.20}}
    MM = {"epa_db": {"off": {"w": {"AAA": 0.6, "BBB": 0.8}}, "def": {"w": {"AAA": 0.4, "BBB": 0.6}}},
          "rz_td": {"off": {"w": {"AAA": 0.0, "BBB": 0.04}}, "def": {"w": {"AAA": 0.0, "BBB": 0.0}}}}
    P = px.predicts(meta, MM, None, {"fatigue": {"play_epa": {"coef": 0.0008, "se": 0.004, "n": 1}}}, (12, []))
    rows = {r["k"]: r for r in P["rows"]}
    assert rows["epa_db"]["off_w"] == pytest.approx(0.7) and rows["epa_db"]["def_w"] == pytest.approx(0.5)
    assert rows["epa_db"]["edge_cases"] == 355 and rows["epa_db"]["factor"] == 0.9
    assert rows["rz_td"]["def_w"] == 0.0 and rows["rz_td"]["edge_cases"] is None
    # a measure missing from the matchup models stays empty rather than invented
    assert rows["sr"]["off_w"] is None and rows["sr"]["factor"] is None
    assert P["carry"]["off_slope"] == 0.41 and P["streaks"] is None
    assert P["travel"] == {"groups": 12, "clear": 0}
    assert [r["k"] for r in P["rows"]] == [k for k, _ in px.MEASURES]
    assert P["edge_targets"] is None
    et = {"games": 959, "groups": {"epa_db": "unit", "epa_rush": "margin"}}
    assert px.predicts(meta, MM, None, {}, (0, []), et)["edge_targets"] == et
