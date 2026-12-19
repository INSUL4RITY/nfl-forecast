"""Team analytics page: fixes from the final outside review (2026-12-19). One regression test, or more, for each confirmed bug:
quarterback availability read once for every panel, games counted as the union of games with a target or a carry, Doubtful told
apart from Out, notes on a gap sorted by direction, a zero in the logs never read as an absence, the game in the address bar
following internal links, and final scores for completed games."""
import json
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "scripts" / "team_analytics"
sys.path.insert(0, str(HERE))
import build_html as bh  # noqa: E402
import depth  # noqa: E402
import page_summary as ps  # noqa: E402
import position_plan as pp  # noqa: E402
import qb_status  # noqa: E402
import refresh_status as rs  # noqa: E402
import role_watch as rw  # noqa: E402
import usage  # noqa: E402

TEMPLATE = (HERE / "template.html").read_text(encoding="utf-8")


# ---- 1: quarterback availability, one reading for every panel
def qb(name, starts=5, **kw):
    return {"name": name, "starts": starts, "dropbacks": 40 * starts, "latest_starter": False, "roster_status": "ACT", "report_status": None,
            "practice_status": None, "report_week": None, "now_team": None, "team_opener": False, "opened_season": False,
            "adj_epa_db": -0.05, "sr": 0.44, "sack_rate": 0.07, "int_worthy": 0.03, **kw}


def test_a_reserve_quarterback_on_this_weeks_report_can_still_play():
    # week 15, Miami: on the reserve list, yet Questionable on the report for the coming game and waiting to be activated
    willis = qb("Opener", 8, roster_status="RES", report_status="Questionable", report_week=15, team_opener=True)
    assert qb_status.state(willis, True, 14, set())[0] == "reserve_open"
    assert qb_status.state(qb("Gone", roster_status="RES"), True, 14, set()) == ("reserve", "on the reserve list")
    assert qb_status.state(willis, True, 14, set(), {"Opener"})[0] == "activated"            # the hand-kept note records an activation
    assert qb_status.PLAYS["reserve"] is False and qb_status.PLAYS["reserve_open"] is None and qb_status.PLAYS["activated"] is True


def test_states_follow_news_then_roster_then_report():
    s = lambda r, **kw: qb_status.state(r, True, 14, set(), **kw)[0]                        # noqa: E731
    assert s(qb("A", news=True, news_status="reported starter")) == "starter"
    assert s(qb("B", news_status="ruled out by his coach")) == "out"
    assert s(qb("C", now_team="BAL")) == "left" and s(qb("D", roster_status=None)) == "left" and s(qb("E", roster_status="CUT")) == "left"
    assert s(qb("F", report_status="Out", report_week=15)) == "out"
    assert s(qb("G", report_status="Questionable", report_week=15)) == "questionable"
    assert s(qb("H", report_status="Questionable", report_week=14)) == "available"           # a report for a game already played
    assert s(qb("I", practice_status="Limited Participation in Practice", report_week=15)) == "practice"
    assert s(qb("J", practice_status="Full Participation in Practice", report_week=15)) == "available"


def miami():
    return {"qbs": [qb("Opener", 8, roster_status="RES", report_status="Questionable", report_week=15, team_opener=True, opened_season=True),
                    qb("Backup", 5, latest_starter=True)],
            "flags": ["Season figures mix quarterbacks.",
                      "Opener (8 starts) is on the reserve list: his games are in the season figures, but he will not play."]}


def test_no_panel_says_will_not_play_about_a_quarterback_who_may():
    info = miami()
    pic = qb_status.unify({"MIA": info}, {}, 14)["MIA"]
    assert not any("will not play" in f for f in info["flags"])                              # it had contradicted the note above it
    assert any("he can play only if he is activated before the game" in f for f in info["flags"])
    assert pic["starter"] == "Backup" and info["qbs"][0]["avail_code"] == "reserve_open"
    plain = {"qbs": [qb("Opener", 8, roster_status="RES", team_opener=True), qb("Backup", 5, latest_starter=True)],
             "flags": ["Opener (8 starts) is on the reserve list: his games are in the season figures, but he will not play."]}
    qb_status.unify({"ATL": plain}, {}, 14)
    assert plain["flags"][0].endswith("but he will not play.")                               # a plain reserve-list quarterback is unchanged


def test_a_watch_note_makes_the_starter_conditional_everywhere():
    info = miami()
    watch = {"MIA": {"player": "Backup", "next": "Opener", "activated": ["Opener"], "text": "", "sources": []}}
    pic = qb_status.unify({"MIA": info}, watch, 14)["MIA"]
    assert pic["settled"] is False and pic["alt"] == "Opener" and info["qbs"][0]["avail_code"] == "activated"
    assert qb_status.open_note(info["avail"]).startswith("not settled")
    c = bh.qb_change("MIA", info)
    assert c["open"] and c["text"].startswith("MIA's quarterback is not settled. If Backup starts (veteran backup, not its opening starter Opener): in ")
    assert "It does not apply if Opener starts." in c["text"] and "MIA starts Backup" not in c["text"]
    assert bh.starter_line("MIA", info)["open"].startswith("not settled")
    settled = {"qbs": [qb("Opener", 8, roster_status="RES", team_opener=True, opened_season=True), qb("Backup", 5, latest_starter=True)], "flags": []}
    qb_status.unify({"ATL": settled}, {}, 14)
    c2 = bh.qb_change("ATL", settled)
    assert not c2["open"] and c2["text"].startswith("ATL starts Backup (veteran backup), not its opening starter Opener. In ")


def test_an_expected_starter_listed_questionable_is_not_settled():
    info = {"qbs": [qb("Starter", 3, latest_starter=True, report_status="Questionable", report_week=15)], "flags": []}
    pic = qb_status.resolve(info, None, 14)
    assert pic["settled"] is False and "Questionable" in pic["why"]


# ---- 2: games with a target or a carry
def test_games_are_the_union_of_games_with_a_target_or_a_carry():
    tg = pd.DataFrame({"posteam": ["AAA"] * 3, "receiver_player_id": ["p1", "p1", "p2"], "game_id": ["g1", "g2", "g1"]})
    ca = pd.DataFrame({"posteam": ["AAA"] * 3, "rusher_player_id": ["p1", "p1", "p3"], "game_id": ["g2", "g3", "g1"]})
    n = usage.games_with_a_touch(tg, ca)
    assert n[("AAA", "p1")] == 3                    # targets in g1 and g2, carries in g2 and g3: the larger of the two counts gave 2
    assert n[("AAA", "p2")] == 1 and n[("AAA", "p3")] == 1


def latest_usage():
    d = sorted((ROOT / "reports" / "team_analytics").glob("2026_week*"))[-1]
    return json.loads((d / "usage.json").read_text(encoding="utf-8"))


def test_saved_usage_counts_match_the_weekly_logs():
    U = latest_usage()
    checked = 0
    for t, rows in U["team_players"].items():
        logs = {(p["name"], p["pos"]): p for p in U["logs"][t]["players"]}
        for r in rows:
            lg = logs.get((r["name"], r["pos"]))
            if lg:
                checked += 1
                assert r["games"] == sum(1 for c in lg["cells"] if c["t"] or c["n"]), (t, r["name"])
    assert checked > 400


# ---- 3: Doubtful is not Out
def test_doubtful_is_counted_as_out_and_never_called_out():
    assert depth.listed_doubtful("listed Out/Doubtful", "week 15 report: Doubtful")
    assert not depth.listed_doubtful("listed Out/Doubtful", "week 15 report: Out")
    assert depth.status_text("listed Out/Doubtful", "week 15 report: Doubtful") == "doubtful (counted as out)"
    assert depth.status_text("listed Out/Doubtful", "week 15 report: Out") == "out"
    assert depth.status_text("listed Questionable") == "questionable" and depth.status_text(None) == ""
    assert "listed Out/Doubtful" in depth.OUT_CLASSES                                        # the analytical assumption is unchanged
    assert bh.status_group("listed Out/Doubtful", 15, 14, "week 15 report: Doubtful") == "doubtful"
    assert bh.status_group("listed Out/Doubtful", 15, 14, "week 15 report: Out") == "confirmed"
    assert bh.status_group("listed Out/Doubtful", 14, 14, "last week's report (week 14): Doubtful") == "awaiting"
    assert bh.STATUS_GROUPS["doubtful"] == "Doubtful" and "doubtful" in rw.LISTED


def test_a_doubtful_player_is_named_as_doubtful_in_the_plan():
    waller = {"name": "Tight End", "pos": "TE", "out": True, "status": "doubtful (counted as out)", "tgt_share": 0.11, "car_share": 0.0}
    out = {"name": "Wide Out", "pos": "WR", "out": True, "status": "out", "tgt_share": 0.2, "car_share": 0.0}
    assert pp.change_line("AAA", [waller], []) == "Changes the season figures miss: Tight End (TE, 11% of targets this season) is doubtful and counted as out."
    both = pp.change_line("AAA", [waller, out], [])
    assert "Tight End (TE, 11% of targets this season, doubtful)" in both and both.endswith("are out or doubtful.")
    assert pp.change_line("AAA", [out], []).endswith("is out.")


def test_the_latest_report_labels_no_doubtful_player_confirmed_out():
    d = sorted((ROOT / "reports" / "team_analytics").glob("2026_week*"))[-1]
    A = pd.read_csv(d / "absences.csv")
    doubt = A[(A.status_class == "listed Out/Doubtful") & A.reason.astype(str).str.endswith("Doubtful")]
    thru = int(json.loads((d / "bundle_meta.json").read_text())["through_week"])
    for x in doubt.itertuples():
        assert bh.status_group(x.status_class, x.last_report_week, thru, x.reason) in ("doubtful", "awaiting"), x.player


# ---- 4: notes on a gap say which way they point
def test_blocking_note_follows_the_ranks_and_the_favoured_side():
    v = lambda t, col, f: "2.50"                                                             # noqa: E731
    assert bh._blocking("AAA", "HHH", "HHH", 24, 3, v)[0] == "supports"                      # weak blocking, strong front, defence favoured
    assert bh._blocking("AAA", "HHH", "AAA", 24, 3, v)[0] == "weakens"
    assert bh._blocking("AAA", "HHH", "AAA", 3, 25, v)[0] == "supports"
    assert bh._blocking("AAA", "HHH", "AAA", 10, 14, v)[0] == "uncertain"                    # ranks within BLOCK_GAP: context only


def test_notes_are_grouped_by_direction_in_a_fixed_order():
    fac = [{"k": "uncertain", "t": "U1."}, {"k": "weakens", "t": "W1."}, {"k": "supports", "t": "S1."}, {"k": "weakens", "t": "W2."}]
    g = ps.factor_groups(fac)
    assert [x["head"] for x in g] == ["What supports it", "What could weaken it", "What is uncertain"]
    assert g[1]["items"] == ["W1.", "W2."]
    assert ps.factor_groups([{"k": "uncertain", "t": "U."}]) == [{"k": "uncertain", "head": "What is uncertain", "items": ["U."]}]
    assert "What could cancel it" not in TEMPLATE and "m.factors" in TEMPLATE


def test_a_supporting_note_is_never_listed_as_a_counterargument():
    f = {"factors": [{"k": "supports", "t": "S."}, {"k": "weakens", "t": "W."}], "neutralisers": ["W."]}
    assert "S." not in f["neutralisers"]            # build_html.find_mismatches keeps supporting notes out of `neutralisers`
    src = (HERE / "build_html.py").read_text(encoding="utf-8")
    assert '"neutralisers": [t for k, t in fac if k != "supports"]' in src


# ---- 5: a zero in the logs is not an absence
def cell(t=0, n=0):
    return {"t": t, "c": 0, "ry": 0, "rtd": 0, "n": n, "uy": 0, "utd": 0}


def log(players: dict) -> dict:
    games = len(next(iter(players.values()))[1])
    return {"games": [{"week": w, "opp": "vs XXX"} for w in range(1, games + 1)],
            "players": [{"name": n, "pos": pos, "status": "", "cells": [cell(t, c) for c, t in zip(car, tgt)]} for n, (pos, car, tgt) in players.items()]}


BACKS = {"Lead": ("RB", [20, 20, 20, 20, 20, 20, 20, 0], [2] * 8), "Next": ("RB", [5, 5, 5, 5, 5, 15, 15, 15], [1] * 8),
         "Traded": ("RB", [10, 10, 10, 10, 10, 0, 0, 0], [0] * 8)}


def test_no_carries_is_never_called_a_missed_game_without_snap_counts():
    c = rw.card("AAA", log(BACKS), {})
    note = next(m for m in c["moves"] if m["name"] == "Lead")["note"]
    assert "does not show he was absent" in note and "whether he played" not in note
    missed = rw.card("AAA", log(BACKS), {"Lead": {"group": "rest", "label": "Rest day", "reason": "r", "missed": 1}})
    lead = next(m for m in missed["moves"] if m["name"] == "Lead")
    assert "he has missed 1 game" in lead["note"]                                            # snap counts, through the absence list, say so
    for text in (rw.check_line(), rw.method()):
        assert "not playing" not in text and "games missed" not in text and "which includes games" not in text
    assert "A zero cannot establish that a player did not take part" in rw.method()


def test_a_player_who_left_the_club_is_never_an_option():
    gone = {"Traded": {"group": rw.GONE, "label": "Left the team", "reason": "left the team (now with XXX)", "missed": 0}}
    names = [m["name"] for m in rw.card("AAA", log(BACKS), gone)["moves"]]
    assert "Traded" not in names and "Traded" in [m["name"] for m in rw.card("AAA", log(BACKS), {})["moves"]]
    back = {"name": "Traded", "pos": "RB", "out": False, "left": True, "xtd": 3.0, "games": 5, "td_total": 2, "car_share_l3": 0.4, "tgt_share_l3": 0.0}
    stay = {"name": "Stays", "pos": "RB", "out": False, "left": False, "xtd": 2.0, "games": 10, "td_total": 1, "car_share_l3": 0.5, "tgt_share_l3": 0.0}
    assert "Traded" not in pp.chance_line([back, stay]) and "Stays" in pp.chance_line([back, stay])
    assert "Traded" not in pp.ball_line("AAA", [back, stay])


# ---- 6: the game in the address bar follows internal links
def test_internal_links_and_the_picker_all_note_the_game():
    assert "if (a.dataset.game) { pickGame(a.dataset.game, false); noteGame(a.dataset.game); }" in TEMPLATE
    assert "?game=${encodeURIComponent(id)}${location.hash}" in TEMPLATE                      # the section part of the address is kept
    assert TEMPLATE.count("noteGame(") == 3                                                  # the link, the menu and the cards


# ---- 7: completed games
def test_final_scores_copy_only_the_scores_and_never_blank_one():
    nxt = pd.DataFrame({"game_id": ["g1", "g2", "g3"], "away_team": ["A", "B", "C"], "away_score": [float("nan"), 20.0, float("nan")],
                        "home_score": [float("nan"), 17.0, float("nan")], "away_rest": [6, 7, 7]})
    games = pd.DataFrame({"game_id": ["g1", "g2", "g9"], "away_score": [31.0, float("nan"), 3.0], "home_score": [21.0, float("nan"), 0.0],
                          "away_rest": [99, 99, 99]})
    out, n = rs.final_scores(nxt, games)
    assert n == 2 and list(out.away_score[:2]) == [31.0, 20.0] and list(out.home_score[:2]) == [21.0, 17.0]
    assert pd.isna(out.away_score[2]) and list(out.away_rest) == [6, 7, 7] and list(out.columns) == list(nxt.columns)


def test_kickoff_time_is_given_in_utc_and_the_page_never_guesses_a_result():
    assert ps.kickoff_utc("2026-12-17", "20:15") == "2026-12-18T01:15:00Z"                   # 20:15 Eastern
    assert ps.kickoff_utc("2026-12-17", None) is None
    assert "result not loaded yet" in TEMPLATE and "It uses no result from this game." in TEMPLATE
    assert "const gameOver = g => !!g.final ||" in TEMPLATE


def test_a_quarterback_ruled_out_in_the_note_is_out_in_every_panel():
    # week 15, New England: the injury-report file had no game status yet for a Monday game; the sourced note said he was out
    info = {"qbs": [qb("Opener", 10, practice_status="Did Not Participate In Practice", report_week=15, team_opener=True, opened_season=True),
                    qb("Backup", 3, latest_starter=True, practice_status="Limited Participation in Practice", report_week=15)],
            "flags": ["Opener (10 starts, the most on the team) practice status in the week 15 report: did not participate in practice. If he returns, "
                      "the passing profile could differ from the recent games."]}
    watch = {"NE": {"player": "Backup", "next": "Third", "unavailable": [{"player": "Opener", "why": "ruled out of week 15"}], "text": "", "sources": []}}
    qb_status.unify({"NE": info}, watch, 14)
    assert info["qbs"][0]["avail_code"] == "out" and info["qbs"][0]["avail"] == "ruled out of week 15"
    assert not any("If he returns" in f for f in info["flags"]) and "but he will not play." in info["flags"][0]
