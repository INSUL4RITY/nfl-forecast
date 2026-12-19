"""Team analytics page: the short view (scripts/team_analytics/page_summary.py, 2026-12-17). UK kickoff times, gaps in points,
which mismatches count, the four-game rule for play-calling labels, quarterback notes and small historical groups."""
import json
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1] / "scripts" / "team_analytics"
sys.path.insert(0, str(HERE))
import build_html as bh  # noqa: E402
import page_summary as ps  # noqa: E402

ETG = {"fitted_on": [2021, 2025], "games": 959, "base": {"margin_per_unit_gap": 4.0, "home_field": 2.0},
       "measures": {"epa_db": {"margin": {"oos_mae_without": 10.3}, "points": {"passes": False, "coef_per_unit": -0.3}},
                    "expl_pass": {"points": {"passes": True, "coef_per_unit": 1.0}}, "pressure": {"points": {"passes": False, "coef_per_unit": 0.5}}}}


# ---- kickoff times
def test_kickoff_is_uk_first_and_names_the_us_day_when_it_differs():
    assert ps.kickoff("2026-12-20", "13:00")["text"] == "Sun 20 Dec, 18:00 UK (13:00 ET)"
    assert ps.kickoff("2026-12-19", "20:20")["text"] == "Sun 20 Dec, 01:20 UK (Sat 20:20 ET)"
    assert ps.kickoff("2026-10-25", "13:00")["uk"] == "Sun 25 Oct, 17:00 UK"          # UK clocks have changed, US clocks have not
    assert "not set" in ps.kickoff("2027-01-10", None)["text"]


# ---- points
def test_overall_gap_in_points_adds_home_field():
    F = {"AAA": {"epa_play": 1.0}, "HHH": {"epa_play": -0.5}}
    p = ps.game_points(F, "AAA", "HHH", False, ETG)
    assert p["gap"] == 1.5 and p["gap_fav"] == "AAA" and p["gap_pts"] == 6.0          # 1.5 x 4.0
    assert p["fav"] == "AAA" and p["total"] == 4.0 and p["head"] == "The numbers favour AAA by about 4 points."
    assert "not a forecast" in p["limit"] and "goes the other way" in p["why"]
    n = ps.game_points(F, "AAA", "HHH", True, ETG)
    assert n["total"] == 6.0 and "Neutral site" in n["why"]
    level = ps.game_points({"AAA": {"epa_play": 0.5}, "HHH": {"epa_play": 0.0}}, "AAA", "HHH", False, ETG)
    assert level["fav"] is None and level["short"] == "level"


def test_unit_gap_points():
    vol = {"epa_db": 40.0, "epa_rush": 25.0}
    assert ps.edge_points("epa_db", -2.0, -0.10, vol, ETG) == 4.0                     # 0.10 a play x 40 dropbacks
    assert ps.edge_points("expl_pass", -1.5, -0.01, vol, ETG) == 1.5                   # points added per 1.0 in the test
    assert ps.edge_points("pressure", 1.5, 0.02, vol, ETG) is None                     # no tested figure of its own
    assert ps.pts(0.4) == "under a point" and ps.pts(-1.2) == "about 1 point" and ps.pts(3.6) == "about 4 points"


# ---- mismatches
def edge(m, score, off="AAA", d="HHH", fav=None, pts=2.0):
    return {"m": m, "score": score, "off": off, "def": d, "favours": fav or off, "detail": "detail", "conf": "moderate", "n_off": 400, "n_def": 410, "pts": pts}


def finding(kind, off="AAA", d="HHH", fav=None, specific=None):
    return {"kind": kind, "offence": off, "defence": d, "favours": fav or off, "evidence": "Evidence.", "mechanism": "Mechanism.", "neutralisers": ["N."],
            "specific": specific, "conf": "limited"}


def test_only_tested_measures_past_the_line_are_main_mismatches():
    CAL = {"edges": {"notable_by_measure": {"epa_db": {"right": 0.66}}}}
    edges = [edge("epa_db", 1.6), edge("epa_rush", 0.7), edge("pressure", 0.2), edge("expl_pass", 0.1)]
    finds = [finding("Passing offence vs pass defence"), finding("Red-zone offence vs red-zone defence"),
             finding("Poor tackling vs yards after contact and catch"), finding("Rushing offence vs run defence", specific="Supported: runs inside.")]
    m = ps.split_mismatches(edges, finds, ["EPA per target to tight ends: AAA first."], CAL, 1.0)
    assert [x["m"] for x in m["main"]] == ["epa_db"] and m["main"][0]["right"] == "66%" and m["main"][0]["mechanism"] == "Mechanism."
    assert [x["m"] for x in m["small"]] == ["epa_rush"]
    text = " ".join(m["untested"])
    assert "Red-zone" in text and "tackling" in text and "tight ends" in text and "runs inside" in text
    assert not any("Red-zone" in x["title"] or "tackling" in x["title"] for x in m["main"] + m["small"])


def test_every_tested_kind_maps_to_a_backtested_headline_measure():
    cal = json.loads((HERE / "matchup_calibration.json").read_text(encoding="utf-8"))
    assert set(ps.TESTED_KINDS.values()) == set(cal["edges"]["headline_measures"])
    assert all(cal["edges"]["notable_by_measure"][m]["right"] >= 0.6 and cal["leave_one_season_out"][m]["error_after"] < 1 for m in ps.TESTED_KINDS.values())


def test_title_names_the_favoured_unit_first():
    assert ps.title(edge("epa_db", 1.0)) == "AAA passing over HHH pass defence"
    assert ps.title(edge("epa_db", 1.0, fav="HHH")) == "HHH pass defence over AAA passing"
    assert ps.title(edge("pressure", 1.0, fav="HHH")) == "HHH pass rush over AAA protection"


# ---- play-callers: no label from fewer than four games
def caller_frame(games, weeks="12-14"):
    T = pd.DataFrame({"def_caller_weeks": [weeks, "all", "all", "all"], "off_caller_weeks": "all", "c_def_games": [games, 13, 13, 13], "c_off_games": 13,
                      "def_caller": ["New Man (since wk 12)", "B", "C", "D"], "off_caller": "X", "c_def_blitz_rate": [0.60, 0.30, 0.28, 0.32], "c_off_proe": [0.0, 5.0, 0.0, 0.0],
                      "c_off_pace_sec": 37.0, "fd_go_rate": [0.2, 0.3, 0.1, 0.2], "fd_decisions": 40, "fd_clear_go_n": 3.0, "fd_clear_go_rate": 0.5, "fd_agree_rate": 0.9, "stc": "S",
                      "pen_off_n": 10, "pen_def_n": 10, "pen_st_n": 5, "games": 13, "net_h2_minus_h1": 0.0, "one_score": "1-1"}, index=["AAA", "BBB", "CCC", "DDD"])
    return T


def test_new_play_caller_is_not_labelled_under_four_games():
    c = bh.coaching_profile("AAA", caller_frame(3))
    assert c["blitz"].startswith("too few games to label (3 games") and c["def_games"] == 3
    assert bh.coaching_profile("AAA", caller_frame(4))["blitz"] == "blitz-heavy"
    assert bh.coaching_profile("BBB", caller_frame(3))["lean"] == "pass-leaning"          # settled teams keep their labels
    assert ps.caller_lines(caller_frame(1), "AAA") == ["New Man has called the AAA defence for 1 game; too few to label its play-calling."]
    assert ps.caller_lines(caller_frame(6), "AAA") == ["New Man has called the AAA defence for 6 games."]
    assert ps.caller_lines(caller_frame(9), "AAA") == [] and ps.caller_lines(caller_frame(3), "BBB") == []


def test_caller_label_says_how_many_games():
    assert bh.caller_label("Shane Day", "confirmed", 14, games=1) == "Shane Day (since wk 14, 1 game)"
    assert bh.caller_label("Sean Payton", "confirmed", 5, games=9) == "Sean Payton (since wk 5, 9 games)"
    assert bh.caller_label("Same Man", "confirmed", None, games=13) == "Same Man"


def test_play_calling_columns_need_four_games_to_be_ranked():
    for k in ("c_off_proe", "c_off_epa", "c_def_blitz_rate", "c_def_epa"):
        n, least = bh.SAMPLE_MIN[k]
        assert n in ("c_off_games", "c_def_games") and least == ps.TENDENCY_MIN == 4


# ---- quarterback notes
def test_watch_note_is_dropped_once_a_starter_is_sourced():
    j = json.loads((HERE / "qb_news_2026.json").read_text(encoding="utf-8"))
    for week, teams in j["watch"].items():
        for t, w in teams.items():
            assert {"player", "next", "text", "sources"} <= set(w) and w["sources"]
            assert all(s["who"] and s["what"] and s["when"] and s["url"].startswith("https://") for s in w["sources"]), t
            assert t in ps.load_watch(2026, int(week), named={}) and t not in ps.load_watch(2026, int(week), named={t: {"starter": w["next"]}})


def test_watch_note_says_whose_numbers_these_are():
    Q = pd.DataFrame({"name_full": ["Back Up"], "teams": ["AAA"], "dropbacks": [3]})
    w = {"player": "First Choice", "next": "Back Up", "text": "Out?", "sources": [{"who": "R", "what": "w", "when": "d", "url": "https://x"}]}
    n = ps.watch_note("AAA", w, [{"name": "First Choice", "dropbacks": 459}], Q, 462)
    assert "describe First Choice: he has 459 of the team's 462" in n["means"] and "has 3, too few" in n["means"]
    shared = ps.watch_note("AAA", w, [{"name": "First Choice", "dropbacks": 207}, {"name": "Back Up", "dropbacks": 276}], Q, 485)
    assert "207 of the 485" in shared["means"] and shared["means"].endswith("Back Up has 276.")


# ---- historical groups
def test_body_clock_groups_are_in_time_order_and_small_ones_marked():
    rows = [{"group": g, "n": n} for g, n in (("3-6pm", 1358), ("6-9pm", 933), ("9pm or later", 5), ("before noon", 693), ("noon-3pm", 3168))]
    s = ps.order_study({"by_body_clock": rows, "by_dir_slot": [{"group": "west 2+ / early", "n": 9}], "rest": [{"group": "x", "n": 30}]})
    assert [r["group"] for r in s["by_body_clock"]] == ps.BODY_ORDER
    assert [r["small"] for r in s["by_body_clock"]] == [False, False, False, False, True]
    assert s["by_dir_slot"][0]["small"] and not s["rest"][0]["small"]
    h = {"group": "west 2+ / early", "n": 9, "vs_same": 3.6, "vs_lo": -2.0, "vs_hi": 9.0}
    line = bh.travel_history_line(h, {"seasons": [2002, 2025], "by_dir_slot": [h]})
    assert "Small sample: under 30 games" in line


# ---- the page itself
def test_template_shows_one_section_and_keeps_the_rest():
    t = (HERE / "template.html").read_text(encoding="utf-8")
    ids = ["rankings", "matchups", "offence", "defence", "stc", "situational", "profiles", "predicts", "method"]
    assert '<section id="summary">' in t and all(f'<section id="{i}" hidden>' in t for i in ids)
    assert "By <strong>Craig Fernandes</strong>" in t and 'id="finds"' in t and '<div id="alerts">' in t
    assert "Code written with Claude Code, an AI coding assistant; I set the questions, the validation design and the tests, and checked every result." in t
    assert "showAll(true)" in t.split("window.__drawAll = ")[1][:60]                      # layout checks see every section


# ---- the record by gap size (outside review, 2026-12-18)
REAL_CAL = json.loads((HERE / "matchup_calibration.json").read_text(encoding="utf-8"))      # the files the page is built from
REAL_ETG = json.loads((HERE / "edge_targets.json").read_text(encoding="utf-8"))


def test_a_gap_of_exactly_half_a_point_or_one_gets_the_right_label():
    """The page had attached the under-0.5 rate to gaps of 0.5 to 1.0. Every rate must sit with its own size, at the edges too."""
    g = ps.gap_record(REAL_CAL)
    lo, hi = g["lo"], g["hi"]
    assert (lo, hi, ps.SHOW_MIN) == (0.5, 1.0, 0.5)
    assert [ps.band(g, s) for s in (0.49, lo, 0.99, hi, -hi, 1.01)] == ["small", "mid", "mid", "notable", "notable", "notable"]
    by, back = REAL_CAL["edges"]["notable_by_measure"]["epa_db"], g["back"]
    at_half, at_one, below = ps.row_record(g, "epa_db", lo), ps.row_record(g, "epa_db", hi), ps.row_record(g, "epa_db", 0.49)
    assert "0.5 to under 1.0" in at_half and f"{REAL_CAL['edges']['mid_by_measure']['epa_db']['hits']} of {REAL_CAL['edges']['mid_by_measure']['epa_db']['cases']}" in at_half
    assert "1.0 or more" in at_one and f"{by['hits']} of {by['cases']} cases" in at_one
    assert "under 0.5" in below and f"{back['small']['hits']:,} of {back['small']['cases']:,}" in below
    # the rate printed for the middle size is the middle size's own, never the under-0.5 one
    t = ps.gap_text(REAL_CAL)
    # the forward record leads (final outside review, 2026-12-19), and each rate still sits with its own size
    fwd = g["fwd"]
    assert fwd["mid"]["cases"] != fwd["small"]["cases"] and f"{fwd['mid']['hits']:,} of {fwd['mid']['cases']:,}" in t["mid_note"]
    assert f"0.5 to under 1.0 went the right way for the unit {fwd['mid']['right']:.0%}" in t["mid_note"]
    assert f"Looking back at 2021-25 the three rates were {back['mid']['right']:.0%}, {back['notable']['right']:.0%} and {back['small']['right']:.0%}" in t["mid_note"]
    assert f"{fwd['small']['cases']:,}" not in t["largest"] and f"{fwd['mid']['right']:.0%}" in t["largest"] and "earlier seasons only" in t["largest"]
    fby = REAL_CAL["forward_edges"]["notable_by_measure"]["epa_db"]
    assert at_one.index(f"{fby['hits']} of {fby['cases']} cases") < at_one.index(f"{by['hits']} of {by['cases']} cases")      # forward first
    assert "when each season was sized with earlier seasons only (2022-25)" in at_one and at_one.endswith("looking back at 2021-25.")


def test_rendered_rows_at_the_two_lines():
    def edge(score):
        return {"score": score, "what": "x", "detail": "d", "favours": "AAA", "w_off": 0.5, "w_def": 0.5, "m": "epa_db", "n_off": 400, "n_def": 400,
                "conf": "medium", "pred": "", "pts": 2.0, "off": "AAA", "def": "BBB"}
    m = ps.split_mismatches([edge(1.0), {**edge(0.5), "m": "epa_rush"}, {**edge(0.49), "m": "pressure", "pts": None}], [], [], REAL_CAL, 1.0)
    assert [r["m"] for r in m["main"]] == ["epa_db"] and [r["m"] for r in m["small"]] == ["epa_rush"]        # 0.49 with no finding is not listed
    assert "1.0 or more" in m["main"][0]["record"] and "0.5 to under 1.0" in m["small"][0]["record"]
    assert "not a margin" in m["main"][0]["pts"] and "expected point" in m["main"][0]["pts"]
    s = ps.summary("AAA", "BBB", None, {"main": [], "small": m["small"], "untested": []}, None, {}, [], [], None, 1.0, REAL_CAL)
    line = s["lines"][0][1][0]
    assert "No gap reaches 1.0" in line and "0.5 to under 1.0" in line and "little more than half" not in line


def test_the_counts_in_the_calibration_file_add_up():
    for rec in (REAL_CAL["edges"], REAL_CAL["forward_edges"]):
        for k in ("notable", "mid", "small"):
            assert abs(rec[f"{k}_hits"] / rec[f"{k}_cases"] - rec[f"{k}_right"]) < 1e-9
        head = rec["headline_measures"]
        assert sum(rec["notable_by_measure"][m]["cases"] for m in head) == rec["notable_cases"]
        assert sum(rec["mid_by_measure"][m]["cases"] for m in head) == rec["mid_cases"]
    assert REAL_CAL["forward_edges"]["seasons"] == [2022, 2023, 2024, 2025]


def test_no_page_text_quotes_a_rate_for_a_gap_size_by_hand():
    """Rates for gap sizes come from gap_text(); the template and the game export must not carry their own."""
    T = HERE / "template.html"
    for f in (T, HERE / "export_games.py"):
        s = f.read_text(encoding="utf-8")
        assert "little more than half" not in s and "0.5 to 1.0 were right" not in s, f.name
    assert "{{GAP_BANDS}}" in T.read_text(encoding="utf-8")


def test_the_top_finding_is_not_worded_as_a_margin():
    import pandas as pd
    T = pd.DataFrame({"team_name": ["Alpha Ayes", "Beta Bees", "Gamma Gees"], "rating_pg": [5.0, 1.0, -2.0], "luck_index": [1.0, 0.0, -1.0],
                      "record": ["3-0", "1-2", "0-3"], "one_score": ["2-0", "1-1", "0-2"]}, index=["AAA", "BBB", "CCC"])
    e = {"score": 2.74, "favours": "BBB", "off": "AAA", "def": "BBB", "m": "epa_db", "pts": 10.2}
    f = ps.findings(T, [{"game": "AAA at BBB", "all": [e]}], None, REAL_CAL, 15, REAL_ETG)[-1]
    by = REAL_CAL["edges"]["notable_by_measure"]["epa_db"]
    assert "worth" not in f["p"] and "not an estimate of the final margin" in f["p"]
    assert "dropbacks" in f["p"] and f"{by['hits']} of {by['cases']} cases" in f["p"] and "2021-25" in f["p"]


def test_the_run_game_warning_travels_with_its_claim():
    assert ps.margin_weak("epa_rush", REAL_ETG) and not ps.margin_weak("epa_db", REAL_ETG)
    assert "weak" in ps.margin_clause("epa_rush", REAL_ETG) and "10.346" in ps.margin_clause("epa_rush", REAL_ETG)
    m = ps.method(REAL_CAL, REAL_ETG)
    assert "look-back test" in m and "had not seen" not in m and "held-out" not in m and "Correction, 18 December 2026" in m
