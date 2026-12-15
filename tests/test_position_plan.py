"""'How each offence can move the ball': yards by position group, who gets the ball, and what the 2021-25 test allows."""
import json
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parents[1] / "scripts" / "team_analytics"
sys.path.insert(0, str(HERE))
import position_plan as PP  # noqa: E402
import usage as US  # noqa: E402

TEAMS = ["AAA", "BBB", "CCC", "DDD"]


def _plan(**over):
    """A hand-made position_plan.json: AAA's tight ends are strong, BBB allows little on the ground and a lot to tight ends."""
    P = {"season": 2026, "through_week": 14, "measures": {}, "qb_venue": {"q1": {"home": {"n": 48, "epa": 0.27}, "road": {"n": 6, "epa": -0.9}},
                                                                          "q2": {"home": {"n": 200, "epa": 0.1}, "road": {"n": 180, "epa": 0.05}}}}
    for m, *_ in PP.ROWS:
        P["measures"][m] = {"mean": 50.0 if m.startswith("rec") else (97.0 if m == "rush_yds" else 4.0), "home": 9.9, "team_games": 412,
                            "off": {"raw": dict.fromkeys(TEAMS, 50.0), "rank": dict.fromkeys(TEAMS, 16), "kept": dict.fromkeys(TEAMS, 0.0), "w": dict.fromkeys(TEAMS, 0.5)},
                            "def": {"raw": dict.fromkeys(TEAMS, 50.0), "rank": dict.fromkeys(TEAMS, 16), "kept": dict.fromkeys(TEAMS, 0.0), "w": dict.fromkeys(TEAMS, 0.5)}}
    te, ru = P["measures"]["rec_yds_TE"], P["measures"]["rush_yds"]
    te["off"]["kept"]["AAA"], te["def"]["kept"]["BBB"], te["def"]["rank"]["BBB"], te["def"]["raw"]["BBB"] = 15.0, 12.0, 32, 80.0
    ru["def"]["kept"]["BBB"], ru["def"]["rank"]["BBB"], ru["def"]["raw"]["BBB"] = -25.0, 1, 70.0
    P.update(over)
    return P


def _player(name, pos, **k):
    return {"name": name, "pos": pos, "out": False, "games": 10, "tgt_share": 0.0, "car_share": 0.0, "tgt_share_l3": 0.0, "car_share_l3": 0.0, "xtd": 0.0, "td_total": 0} | k


def test_effects_recover_team_differences_and_shrink_them():
    rng = np.random.default_rng(3)
    off, de = dict(zip(TEAMS, (20, 5, -5, -20))), dict(zip(TEAMS, (-15, 0, 5, 10)))
    rows = []
    for wk in range(1, 25):
        a, b, c, d = rng.permutation(TEAMS)
        for i, (o, q, h) in enumerate(((a, b, 1), (b, a, -1), (c, d, 1), (d, c, -1))):
            rows.append({"game_id": f"{wk}_{i // 2}", "posteam": o, "defteam": q, "week": wk, "is_home": h, "y": 100 + off[o] + de[q] + rng.normal(0, 12), "n": 1.0})
    e = PP.effects(pd.DataFrame(rows), TEAMS)
    assert e["off"]["eff"].idxmax() == "AAA" and e["def"]["eff"].idxmin() == "AAA"                # the defence that allows least
    assert abs(e["off"]["eff"].sum()) < 0.1 and ((e["off"]["w"] > 0) & (e["off"]["w"] < 1)).all()
    assert e["mean"] == pytest.approx(100, abs=5)


def test_only_measures_that_held_up_get_an_expected_value():
    T = PP.TEST["measures"]
    for m, r in T.items():                                                                        # the rule written down before the test
        assert r["holds"] == (r["ci_def"][0] > 0 and r["rmse_both"] < r["rmse_offence"]), m
    rows = {r["m"]: r for r in PP.rows_for(_plan(), "AAA", "BBB", 1)}
    assert {m for m, r in rows.items() if "exp" in r} == {m for m in rows if T[m]["holds"]}
    assert "exp" not in rows["rush_yaco"] and "lean" not in rows["yac_TE"]


def test_expected_yards_use_the_fitted_weights_and_the_pooled_home_effect():
    t = PP.TEST["measures"]["rec_yds_TE"]
    r = {x["m"]: x for x in PP.rows_for(_plan(), "AAA", "BBB", -1)}["rec_yds_TE"]
    assert r["exp"] == pytest.approx(50 - t["home"] + t["b_off"] * 15 + t["b_def"] * 12, abs=0.01)   # not this season's own 9.9 home effect
    assert r["lean"] == "offence" and r["d_rank"] == 32


def test_routes_and_what_the_defence_gives_up():
    rows = PP.rows_for(_plan(), "AAA", "BBB", 0)
    txt = PP.route_lines("AAA", "BBB", rows)
    assert txt[0].startswith("Best route: tight ends.") and txt[1].startswith("Hardest route: the run game.")
    prof = PP.profile_lines("BBB", rows)
    assert prof[0].startswith("BBB gives up: receiving yards to tight ends (80 a game, most)")
    assert prof[1].startswith("BBB takes away: rushing yards to backs (70 a game, fewest)")
    even = PP.rows_for(_plan(), "CCC", "DDD", 0)
    assert PP.route_lines("CCC", "DDD", even) == ["No route stands out: every position group is expected close to a league-average game."]
    assert PP.profile_lines("DDD", even) == []


def test_run_wall_needs_a_top_eight_defence_and_says_the_shift_is_small():
    rows = PP.rows_for(_plan(), "AAA", "BBB", 0)
    assert "BBB is hard to run on" in PP.run_wall_line("AAA", "BBB", rows) and "usually small" in PP.run_wall_line("AAA", "BBB", rows)
    assert PP.run_wall_line("CCC", "DDD", PP.rows_for(_plan(), "CCC", "DDD", 0)) is None


def test_quarterback_line_flags_a_thin_sample_in_this_setting():
    P = _plan()
    road = PP.qb_line("AAA", {"id": "q1", "name": "Back Up"}, P, -1, True)
    assert "54 dropbacks this season (48 at home and 6 on the road)" in road and "too few on the road to judge him there" in road
    assert "-0.9" not in road and "0.27" not in road                                              # no averages from a handful of dropbacks
    assert "not clearly so" in road
    full = PP.qb_line("AAA", {"id": "q2", "name": "Regular One"}, P, -1, False)
    assert "200 at home at +0.10 EPA each" in full and "too few" not in full and "open the season" not in full
    assert "no 2026 dropbacks" in PP.qb_line("AAA", {"id": "zz", "name": "New Man"}, P, 1, False)
    assert PP.qb_line("AAA", None, P, 1, False) is None
    assert "too few" not in PP.qb_line("AAA", {"id": "q1", "name": "Back Up"}, P, 0, True)         # neutral site: no venue claim


def test_players_out_new_and_scoring_chances():
    pl = [_player("Gone Guy", "WR", out=True, tgt_share=0.22), _player("Lead Back", "RB", car_share=0.5, car_share_l3=0.6, xtd=6.0, td_total=2),
          _player("Top Target", "TE", tgt_share=0.2, tgt_share_l3=0.25, xtd=3.0, td_total=7), _player("Small Role", "WR", out=True, tgt_share=0.03)]
    new = [{"name": "J.K. Newman", "pos": "RB", "from": "DEN", "first_week": 14, "carries": 99, "rush_yds": 324, "targets": 10, "rec_yds": 31}]
    c = PP.change_line("AAA", pl, new)
    assert "Gone Guy (WR, 22% of targets this season) is out" in c and "Small Role" not in c
    assert "J.K. Newman (RB, from DEN: 99 carries for 324 yards and 10 targets for 31 yards there) is new" in c
    assert "Gone Guy" not in PP.ball_line("AAA", pl) and "Lead Back 60%" in PP.ball_line("AAA", pl)
    s = PP.chance_line(pl)
    assert s.index("Lead Back") < s.index("Top Target") and "2 scored in 10 games" in s            # chances, not last week's scorer, set the order


def test_newcomers_are_recent_moves_with_a_real_role_elsewhere():
    ros = pd.DataFrame([{"gsis_id": g, "team": t, "week": w, "status": "ACT"} for g, spells in
                        {"a": [("DEN", 1, 12), ("JAX", 14, 15)], "b": [("DEN", 1, 4), ("JAX", 5, 15)], "c": [("DEN", 1, 12), ("JAX", 14, 15)]}.items()
                        for t, lo, hi in spells for w in range(lo, hi + 1)])
    P = pd.DataFrame([{"id": "a", "name": "New Back", "pos": "RB", "team": "DEN", "carries": 99, "rush_yds": 324, "targets": 10, "rec_yds": 31},
                      {"id": "a", "name": "New Back", "pos": "RB", "team": "JAX", "carries": 9, "rush_yds": 47, "targets": 0, "rec_yds": 0},
                      {"id": "b", "name": "Old Move", "pos": "WR", "team": "DEN", "carries": 0, "rush_yds": 0, "targets": 60, "rec_yds": 400},
                      {"id": "c", "name": "Bit Part", "pos": "WR", "team": "DEN", "carries": 0, "rush_yds": 0, "targets": 12, "rec_yds": 80}])
    n = US.newcomers(P, ros, 14)
    assert [x["name"] for x in n["JAX"]] == ["New Back"] and n["JAX"][0]["carries"] == 99 and n["JAX"][0]["from"] == "DEN"


def test_place_reads_from_the_nearer_end():
    assert PP.place(1) == "most" and PP.place(9) == "9th most" and PP.place(32) == "fewest" and PP.place(24) == "9th fewest"
    assert PP.place(1, first_is_most=False) == "fewest" and PP.place(30, first_is_most=False) == "3rd most"


def test_game_plan_is_complete_neutral_and_has_no_player_ids():
    pl = {"AAA": [_player("Lead Back", "RB", id="00-0012345", car_share_l3=0.6, xtd=6.0)]}
    g = PP.game_plan(_plan(), "AAA", "BBB", False, pl, {}, {"AAA": {"id": "q1", "name": "Back Up"}}, {"AAA": True}, {"AAA": -1.0, "BBB": 2.0}, {"AAA": 25, "BBB": 5},
                     "Rain likely: 68°F at kickoff, wind 12 mph (gusts 28), 85% chance.")
    assert [s["off"] for s in g["sides"]] == ["AAA", "BBB"] and len(g["sides"][0]["rows"]) == len(PP.ROWS)
    assert "to BBB" in g["lines"][0] and g["lines"][1].startswith("Weather: Rain likely: 68°F at kickoff, wind 12 mph.") and "do not include it" in g["lines"][1]
    assert "do not include it" not in PP.weather_line("Dry: 50°F at kickoff, wind 5 mph (x).")
    txt = json.dumps(g) + PP.note() + PP.method()
    assert not re.search(r"00-00\d{5}", txt) and not re.search(r"\bbets?\b|betting|against the spread|\bodds\b|\bprop\b|anytime", txt, re.I)
    assert PP.game_plan(None, "AAA", "BBB", False, {}, {}, {}, {}, {}, {}, None) is None           # reports built before this block
