"""Team analytics page: a possible response under each main mismatch, and the note on gaps that describe one passing game
(scripts/team_analytics/responses.py, 2026-12-19, after an outside review). A response is an untested option chosen by rule."""
import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parents[1] / "scripts" / "team_analytics"
sys.path.insert(0, str(HERE))
import build_html as bh  # noqa: E402
import responses as rs  # noqa: E402

T = pd.DataFrame({"c_def_blitz_rate": [0.30, 0.25], "c_def_epa_blitz": [0.12, -0.02], "c_def_epa_noblitz": [0.26, 0.14],
                  "ngs_def_pressure_blitz": [0.47, float("nan")], "ngs_def_pressure_no_blitz": [0.34, float("nan")], "ngs_def_split_safety": [0.54, float("nan")],
                  "off_epa_rush_box7p": [0.02, -0.10], "off_n_rush_box7p": [188, 12], "off_epa_rush_box6m": [0.03, -0.05], "off_n_rush_box6m": [147, 200],
                  "c_off_early_pass_rate": [0.49, 0.55]}, index=["AAA", "HHH"])
QB = {"AAA": {"name": "A Passer", "epa_clean": 0.13, "db_clean": 140.0, "epa_hit_sack": -1.42, "db_hit": 28.0, "epa_vs_blitz": -0.06, "db_blitz": 154.0,
              "epa_no_blitz": 0.13, "db_noblitz": 339.0},
      "HHH": {"name": "H Backup", "epa_clean": 0.2, "db_clean": 31.0, "epa_hit_sack": -0.9, "db_hit": 11.0, "epa_vs_blitz": 0.1, "db_blitz": 13.0}}
ROWS = {"rec_yds_RB": {"m": "rec_yds_RB", "exp": 20.4, "lg": 32.3}, "yac_WR": {"m": "yac_WR", "o": 2.9, "d": 4.3, "lg": 4.5}}
SPLITS = [{"team": "HHH", "side": "def", "rows": [{"caller": "Old Caller", "weeks": "1-9", "games": 9, "blitz_rate": 0.381, "charted_db": 333},
                                                     {"caller": "New Caller", "weeks": "10-13", "games": 4, "blitz_rate": 0.294, "charted_db": 153}]}]


def row(m, fav, off="AAA", d="HHH", score=1.2):
    return {"m": m, "off": off, "def": d, "favours": fav, "score": score, "title": "t"}


def respond(r, gaps=None, splits=None, rows=ROWS):
    return rs.response(r, T, QB.get, rows, lambda off, k: (gaps or {}).get((off, k)), splits or [])


# ---- linked gaps
def test_gaps_on_one_passing_game_are_named_and_not_added():
    main = [row("epa_db", "HHH", score=2.68), row("expl_pass", "HHH", score=2.01), row("pressure", "HHH", score=1.47), row("epa_rush", "HHH")]
    assert rs.linked(main) == ["Three of these gaps describe one passing game, AAA's: passing 2.68, big passing plays 2.01, pass rush against protection 1.47. "
                               "All favour HHH, and they overlap: do not add them up."]
    two = rs.linked([row("epa_db", "AAA", score=1.21), row("expl_pass", "AAA", score=1.52)])
    assert two[0].startswith("Two of these gaps") and "Both favour AAA" in two[0]
    assert rs.linked([row("epa_db", "AAA"), row("pressure", "HHH")]) == []            # the same offence, but they point opposite ways
    assert rs.linked([row("epa_db", "AAA"), row("epa_db", "AAA", off="HHH", d="AAA")]) == []      # two different passing games
    assert rs.linked([row("epa_db", "AAA"), row("epa_rush", "AAA")]) == []            # a run-game gap is not part of a passing game


# ---- one response per measure and direction
def test_the_side_on_the_wrong_end_responds():
    assert respond(row("pressure", "HHH"))["who"] == "AAA" and respond(row("pressure", "AAA"))["who"] == "HHH"
    for m in rs.WORD:
        for fav in ("AAA", "HHH"):
            r = respond(row(m, fav))
            assert r["who"] != fav and r["text"].endswith("the gap is not showing.") and " can " in r["text"].split(".")[0]


def test_protection_gap_quotes_the_quarterback_with_and_without_a_hit():
    t = respond(row("pressure", "HHH"))["text"]
    assert t.startswith("AAA can get the ball out faster, keep an extra blocker in, or throw screens.")
    assert "A Passer has averaged +0.13 EPA per dropback when not hit or sacked (140 dropbacks) and -1.42 when he is (28)" in t
    assert "includes the cost of the sacks themselves" in t and "If A Passer is kept clean early" in t
    few = respond(row("pressure", "AAA", off="HHH", d="AAA"))["text"]                  # 11 dropbacks with a hit or sack: under the floor
    assert "H Backup has too few dropbacks to split by hit or sack (11 with one)." in few


def test_passing_gap_against_the_offence_points_at_the_run_and_the_backs():
    run = {("AAA", "epa_rush"): {"score": 0.53, "favours": "HHH"}}
    t = respond(row("epa_db", "HHH"), gaps=run)["text"]
    assert "Its run-game gap here is 0.53 in HHH's favour; passes to its backs are expected to gain 20 yards against a league 32." in t
    alone = respond(row("epa_db", "HHH"))["text"]                                     # no run-game gap to quote: the backs' figure stands alone
    assert "Passes to its backs are expected to gain 20 yards against a league 32." in alone and "run-game gap" not in alone


def test_blitz_figures_name_both_play_callers_after_a_change():
    t = respond(row("epa_db", "AAA"), splits=SPLITS)["text"]
    assert ("HHH has sent five or more rushers on 25% of dropbacks in 4 games under New Caller (38% in 9 games under Old Caller; a short run of games is a small "
            "sample), allowing -0.02 EPA per dropback when it does and +0.14 when it does not.") in t
    assert "A Passer has averaged -0.06 EPA per dropback against five or more (154 dropbacks) and +0.13 against four or fewer (339)." in t
    same = respond(row("epa_db", "AAA"))["text"]
    assert "under New Caller" not in same and "HHH has sent five or more rushers on 25% of dropbacks, allowing" in same
    assert rs.caller_split("HHH", "def", SPLITS)["now"]["caller"] == "New Caller" and rs.caller_split("AAA", "def", SPLITS) is None


def test_quiet_front_quotes_pressure_with_and_without_extra_rushers():
    t = respond(row("pressure", "HHH", off="HHH", d="AAA"))["text"]                    # HHH protects well: AAA's defence responds
    assert "AAA gets pressure on 47% of its blitzes and 34% of its other dropbacks (Next Gen Stats), and has sent five or more rushers on 30% of dropbacks." in t
    assert "H Backup has averaged" not in t                                           # 13 blitzed dropbacks: under the floor, so no figure
    fallback = respond(row("pressure", "AAA"))["text"]                                # HHH has no Next Gen figures: the blitz rate stands in
    assert "HHH has sent five or more rushers on 25% of dropbacks" in fallback


def test_run_game_and_big_play_responses_use_their_own_figures():
    box = respond(row("epa_rush", "AAA"))["text"]
    assert "Against seven or more in the box AAA has averaged +0.02 EPA per run (188 runs), against six or fewer +0.03 (147)." in box
    thin = respond(row("epa_rush", "HHH", off="HHH", d="AAA"))["text"]                 # 12 runs against a loaded box: no figure
    assert "Against seven or more" not in thin and thin.startswith("AAA can bring an extra defender into the box.")
    early = respond(row("epa_rush", "HHH"), gaps={("AAA", "epa_db"): {"score": 0.41, "favours": "HHH"}})["text"]
    assert "AAA has passed on 49% of early downs under its current play-caller; its passing gap here is 0.41 in HHH's favour." in early
    deep = respond(row("expl_pass", "HHH", off="HHH", d="AAA"))["text"]
    assert "AAA has shown two-deep shells on 54% of snaps (Next Gen Stats)." in deep
    under = respond(row("expl_pass", "HHH"))["text"]
    assert "Its wide receivers average 2.9 yards after the catch (league 4.5); HHH allows 4.3." in under
    assert rs.response({"m": "epa_db", "favours": "AAA"}, T, QB.get, {}, lambda *a: None, []) is None       # a row without its teams gets none


# ---- the build and the page
def test_blitz_caution_quotes_the_split_when_the_caller_changed():
    bh.CALLERS["splits"] = SPLITS
    try:
        assert bh.caller_blitz_split("HHH") == " It is 29.4% in 4 games under New Caller (153 dropbacks) and was 38.1% in 9 games under Old Caller."
        assert bh.caller_blitz_split("AAA") == ""
    finally:
        bh.CALLERS["splits"] = []


def test_template_labels_a_response_untested_and_draws_the_workload_watch():
    t = (HERE / "template.html").read_text(encoding="utf-8")
    assert '<span class="lbl">A possible response</span><span class="pill">untested</span>' in t
    assert "<b>Linked gaps.</b>" in t and "function watchBlock(s)" in t and "${watchBlock(s)}" in t and "P.watch_note" in t
