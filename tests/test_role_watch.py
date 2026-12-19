"""Team analytics page: the workload watch (scripts/team_analytics/role_watch.py) and the check behind its one line of
advice (backtest_role_usage.py), both added on 2026-12-19 after an outside review. The card describes and never projects."""
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "scripts" / "team_analytics"
sys.path.insert(0, str(HERE))
import backtest_role_usage as bru  # noqa: E402
import role_watch as rw  # noqa: E402


def cell(t=0, n=0):
    return {"t": t, "c": 0, "ry": 0, "rtd": 0, "n": n, "uy": 0, "utd": 0}


def log(players: dict, weeks=None) -> dict:
    """players: name -> (pos, [carries per game], [targets per game])."""
    games = len(next(iter(players.values()))[1])
    return {"games": [{"week": w, "opp": "vs XXX"} for w in (weeks or range(1, games + 1))],
            "players": [{"name": n, "pos": pos, "status": "", "cells": [cell(t, c) for c, t in zip(car, tgt)]} for n, (pos, car, tgt) in players.items()]}


ZERO = [0] * 8
#                 carries by game                      targets by game
BACKS = {"Lead": ("RB", [20, 20, 20, 20, 20, 10, 10, 10], [2] * 8),
         "Next": ("RB", [5, 5, 5, 5, 5, 15, 15, 15], [1] * 8),
         "Third": ("RB", [5, 5, 5, 5, 5, 5, 5, 5], ZERO),
         "Wide": ("WR", ZERO, [7] * 8)}


def test_shares_compare_the_last_three_games_with_the_games_before_them():
    S = {x["name"]: x for x in rw.shares(log(BACKS))}
    nxt = S["Next"]
    assert nxt["stat"] == "carries" and nxt["counts"] == [15, 15, 15] and nxt["totals"] == [30, 30, 30] and nxt["weeks"] == [6, 7, 8]
    assert round(nxt["earlier"], 4) == round(25 / 150, 4) and nxt["last3"] == 0.5 and round(nxt["change"], 4) == round(0.5 - 25 / 150, 4)
    assert round(nxt["season"], 4) == round(70 / 240, 4)
    assert S["Wide"]["stat"] == "targets" and S["Wide"]["change"] == 0 and S["Next"]["tgt"] == [1, 1, 1]
    assert rw.shares(log({"A": ("RB", [5, 5, 5], [0, 0, 0])})) == []                  # three games: nothing to compare with


def test_a_move_that_lasts_is_listed_and_a_one_game_blip_is_not():
    c = rw.card("AAA", log(BACKS), {})
    names = [m["name"] for m in c["moves"]]
    assert set(names) == {"Next", "Lead"}                                            # a steady share (Third, Wide) is not a move
    assert all(m["note"] == "" for m in c["moves"]) and c["weeks"] == [6, 7, 8]
    spike = {**BACKS, "Lead": ("RB", [20, 20, 20, 20, 20, 20, 20, 5], BACKS["Lead"][2]), "Next": ("RB", [5, 5, 5, 5, 5, 5, 5, 20], BACKS["Next"][2])}
    S = {x["name"]: x for x in rw.shares(log(spike))}
    assert abs(S["Next"]["change"]) >= rw.MOVE and rw.one_game(S["Next"])[0] == 8     # the whole change is week 8
    assert rw.one_game({x["name"]: x for x in rw.shares(log(BACKS))}["Next"]) is None
    assert [m["name"] for m in rw.card("AAA", log(spike), {})["moves"]] == []         # one game either way: left out


def test_a_fall_with_a_game_of_none_is_shown_and_says_what_the_log_cannot():
    gone = {**BACKS, "Lead": ("RB", [20, 20, 20, 20, 20, 20, 20, 0], BACKS["Lead"][2]), "Next": ("RB", [5, 5, 5, 5, 5, 5, 5, 5], BACKS["Next"][2])}
    c = rw.card("AAA", log(gone), {})
    lead = next(m for m in c["moves"] if m["name"] == "Lead")
    assert "one game accounts for the change" in lead["note"]
    assert "No carries in week 8. That does not show he was absent: the log records carries and targets, not who took the field." in lead["note"]
    missed = rw.card("AAA", log(gone), {"Lead": {"group": "practice", "label": "Practice report", "reason": "Week 9 report: Questionable", "missed": 1}})
    assert missed["moves"] == [] or all(m["name"] != "Lead" for m in missed["moves"])  # a labelled regular gets a room instead


def test_a_regular_with_a_status_label_gets_his_room_with_carries_and_targets_apart():
    st = {"Lead": {"group": "confirmed", "label": "Confirmed out", "reason": "Week 9 report: Out", "missed": 0},
          "Third": {"group": "confirmed", "label": "Confirmed out", "reason": "Reserve list (week 9 roster)", "missed": 4}}
    rows = [{"m": "rush_yds", "exp": 87.2, "lg": 97.3}, {"m": "rec_yds_RB", "exp": 38.1, "lg": 32.3}]
    c = rw.card("AAA", log(BACKS), st, rows, "HHH")
    room = c["rooms"][0]
    assert room["player"] == "Lead" and room["label"] == "Confirmed out" and room["head"] == "Other backs"
    assert [o["name"] for o in room["others"]] == ["Next"]                            # Third is confirmed out himself; a receiver is not a back
    assert room["others"][0]["car"] == [15, 15, 15] and room["others"][0]["tgt"] == [1, 1, 1]
    assert room["text"] == "Week 9 report: Out. He has 54% of AAA's carries this season and 30 of 90 over the last three games."
    assert room["group_line"] == ("Group estimate against HHH: rushing by backs 87 yards (league 97); passes to backs 38 yards (league 32). "
                                  "It is a figure for the group and does not say who gets the yards.")
    assert all(m["pos"] != "RB" for m in c["moves"])                                  # backs are in the room, not listed again as moves
    rest = rw.card("AAA", log(BACKS), {"Lead": {"group": "rest", "label": "Rest day", "reason": "x", "missed": 0}})
    assert rest["rooms"] == []                                                        # a rest day is not a label here


def test_a_bit_part_or_a_player_who_is_out_is_not_a_move():
    tiny = {**BACKS, "Spare": ("WR", ZERO, [0, 0, 0, 0, 0, 1, 1, 1]), "Other": ("WR", ZERO, [9] * 8)}
    S = {x["name"]: x for x in rw.shares(log(tiny))}
    assert max(S["Spare"]["last3"], S["Spare"]["earlier"]) < rw.ROLE_MIN["targets"]
    assert all(m["name"] != "Spare" for m in rw.card("AAA", log(tiny), {})["moves"])
    out = rw.card("AAA", log(BACKS), {"Next": {"group": "confirmed", "label": "Confirmed out", "reason": "Week 9 report: Out", "missed": 0}})
    assert all(m["name"] != "Next" for m in out["moves"])
    assert len(rw.card("AAA", log(BACKS), {})["moves"]) <= rw.MAX_MOVES


def test_nothing_to_flag_and_no_log():
    flat = {"A": ("RB", [10] * 8, ZERO), "B": ("RB", [10] * 8, ZERO)}
    c = rw.card("AAA", log(flat), {})
    assert c["rooms"] == [] and c["moves"] == [] and c["none"].startswith("Nothing to flag for AAA")
    assert rw.card("AAA", None, {}) is None


def test_the_advice_line_quotes_the_saved_check_and_never_projects():
    line = rw.check_line()
    b, j = rw.CHECK["by_pos"], rw.CHECK["jump"]
    assert f"{b['all']['cases']:,} player-games" in line and f"{100 * b['RB']['err_last3']:.1f} points of error" in line
    assert f"{j['zeros']} of those {j['cases']} next games had no carry or target" in line and line.endswith("not a projection.")
    m = rw.method()
    assert "never projects a share" in m and "selects on the outcome" in m and "one season" in m.lower()
    assert b["RB"]["range"][1] < 0 < b["WR"]["range"][1] and b["TE"]["range"][0] < 0 < b["TE"]["range"][1]     # only the backs' range excludes zero, as the text says


# ---- the check itself
def test_check_takes_second_and_third_options_and_scores_both_guesses():
    L = {"AAA": log({"One": ("RB", [20] * 7 + [20], [0] * 8), "Two": ("RB", [6] * 3 + [12] * 3 + [9, 9], [0] * 8),
                     "Three": ("RB", [4] * 8, [0] * 8), "Four": ("RB", [1] * 8, [0] * 8)})}
    R = bru.cases(L, last_week=8)
    assert sorted(R.player.unique()) == ["Three", "Two"] and sorted(R.week.unique()) == [7, 8]
    r = R[(R.player == "Two") & (R.week == 7)].iloc[0]                                # games 1-6 before game 7
    tot = [31, 31, 31, 37, 37, 37]
    assert abs(r.season - 54 / sum(tot)) < 1e-9 and abs(r.last3 - 36 / 111) < 1e-9 and abs(r.earlier - 18 / 93) < 1e-9
    assert abs(r.next - 9 / 34) < 1e-9 and abs(r.e_last3 - abs(36 / 111 - 9 / 34)) < 1e-9 and bool(r.jump)
    assert bru.cases(L, last_week=7).week.max() == 7                                  # nothing past the report's last week
    s = bru.summarise(R, boot=50)
    assert s["by_pos"]["RB"]["cases"] == len(R) and s["by_pos"]["all"]["cases"] == len(R) and s["jump"]["cases"] == int(R.jump.sum())
    assert s["by_pos"]["WR"] == {"cases": 0, "err_season": None, "err_last3": None, "diff": None, "range": None}      # a position with no case
    assert bru.week_range(R, 50) == bru.week_range(R, 50)                             # a fixed seed: the same range every run


def test_saved_check_matches_a_rerun_on_the_report_it_names():
    d = HERE.parents[1] / "reports" / "team_analytics" / rw.CHECK["source"].split("/")[0]
    if not d.exists():
        return
    out = bru.run(d, boot=50)
    for pos, v in out["by_pos"].items():
        saved = rw.CHECK["by_pos"][pos]
        assert (v["cases"], v["err_season"], v["err_last3"], v["diff"]) == (saved["cases"], saved["err_season"], saved["err_last3"], saved["diff"])
    assert {k: out["jump"][k] for k in ("cases", "zeros", "next", "last3", "season")} == {k: rw.CHECK["jump"][k] for k in ("cases", "zeros", "next", "last3", "season")}
    assert json.loads((HERE / "role_usage_check.json").read_text(encoding="utf-8"))["rise"] == bru.JUMP == rw.MOVE


# ---- the build
def test_build_maps_absence_labels_to_the_names_in_the_game_logs():
    import pandas as pd
    import build_html as bh
    A = pd.DataFrame({"team": ["AAA", "AAA", "AAA"], "gsis_id": ["00-1", "00-2", "00-9"], "status_group": ["practice", "rest", "confirmed"],
                      "status_label": ["Practice report", "Rest day", "Confirmed out"], "reason": ["week 15 report: Questionable", "rest", "reserve list"],
                      "games_missed": [1.0, 0.0, 3.0]})
    US = {"team_players": {"AAA": [{"id": "00-1", "name": "Lead"}, {"id": "00-2", "name": "Next"}]}}
    assert bh.player_status(A, US) == {"AAA": {"Lead": {"group": "practice", "label": "Practice report", "reason": "Week 15 report: Questionable", "missed": 1}}}
    assert bh.player_status(A.drop(columns=["status_group"]), US) == {} and bh.player_status(A, None) == {}      # older data: no cards, no error
