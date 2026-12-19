"""Team analytics page: fixes from the second outside review (2026-12-19). A gap that rests on one unit names that unit, a
status says what its evidence is, the hand-kept coaching sources reach the page, and a link can open the page on one game."""
import copy
import json
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parents[1] / "scripts" / "team_analytics"
sys.path.insert(0, str(HERE))
import build_html as bh  # noqa: E402
import callers  # noqa: E402
import page_summary as ps  # noqa: E402


def edge(m, z_off, z_def, w_off=0.5, w_def=0.5, off="AAA", d="HHH"):
    """z_off and z_def are the two parts of the score, > 0 favouring the offence, as build_html.mismatches stores them."""
    z = z_off + z_def
    return {"m": m, "score": abs(z), "off": off, "def": d, "favours": off if z >= 0 else d, "detail": "detail", "conf": "moderate",
            "n_off": 400, "n_def": 410, "pts": 2.0, "w_off": w_off, "w_def": w_def, "z_off": z_off, "z_def": z_def}


# ---- 01: the unit behind a gap
def test_a_defence_with_no_weight_is_not_named_in_the_headline():
    weak = edge("epa_rush", -1.08, 0.0, w_def=0.0)                  # week 15: every run defence kept a weight of zero
    assert ps.driver(weak) == "off" and ps.solo(weak) == "off"
    assert ps.title(weak) == "AAA has struggled to run the ball"    # it had read "HHH run defence over AAA run game"
    assert ps.title(edge("epa_rush", 1.1, 0.0, w_def=0.0)) == "AAA has run the ball well"
    note = ps.driver_note(weak)
    assert "comes from AAA's run game alone" in note and "HHH's run defence carries no weight" in note and "context only" in note


def test_a_near_average_unit_keeps_the_headline_and_gets_a_note():
    e = edge("epa_db", -0.06, 1.63)                                 # an average passing game against a poor pass defence
    assert ps.driver(e) == "def" and ps.solo(e) is None             # the offence has weight, it is only close to average
    assert ps.title(e) == "AAA passing over HHH pass defence"
    assert ps.driver_note(e) == "; nearly all of this gap comes from HHH's pass defence: AAA's passing is close to the league average once its opponents are counted"


def test_a_gap_both_units_feed_is_unchanged():
    e = edge("pressure", -0.5, -0.4)
    assert ps.driver(e) is None and ps.driver_note(e) == "" and ps.title(e) == "HHH pass rush over AAA protection"
    old = {k: v for k, v in e.items() if k not in ("z_off", "z_def")}          # an edge saved before the parts were stored
    assert ps.driver(old) is None and ps.title(old) == "HHH pass rush over AAA protection"


def test_one_sided_rule_is_a_tenth_of_the_gap():
    assert ps.driver(edge("epa_db", 0.91, 0.09)) == "off"
    assert ps.driver(edge("epa_db", 0.90, 0.10)) is None            # exactly a tenth is still two-sided
    assert ps.driver(edge("epa_db", 0.0, 0.0)) is None


def test_every_measure_has_a_headline_for_each_unit_and_direction():
    for m in ("epa_db", "epa_rush", "pressure", "expl_pass"):
        seen = {ps.title(edge(m, z, 0.0, w_def=0.0)) for z in (1.0, -1.0)} | {ps.title(edge(m, 0.0, z, w_off=0.0)) for z in (1.0, -1.0)}
        assert len(seen) == 4 and all(" over " not in t for t in seen)
        assert "which has" in ps.title(edge(m, 1.0, 0.0, w_def=0.0), {"AAA": "Aces'"}, poss=True)


def test_solo_rows_say_whom_the_gap_favours():
    row = ps.split_mismatches([{**edge("epa_rush", -1.08, 0.0, w_def=0.0)}], [], [], None, 1.0)["main"][0]
    assert row["solo"] and row["favours"] == "HHH" and row["title"] == "AAA has struggled to run the ball"
    two = ps.split_mismatches([edge("epa_db", 0.7, 0.6)], [], [], None, 1.0)["main"][0]
    assert "solo" not in two
    s = ps.summary("AAA", "HHH", None, {"main": [], "small": [{**row, "score": 0.69}], "untested": []}, None, {}, [], [], None, 1.0)
    assert s["lines"][0][1][0].startswith("No gap reaches 1.0, the line for a main mismatch. The largest, at 0.69, is that AAA has struggled to run the ball")


# ---- 02: what a status rests on
def test_status_groups_separate_this_week_from_games_already_played():
    g = lambda c, w: bh.status_group(c, w, 14)                       # noqa: E731  (report for week 15 is the coming game)
    assert g("confirmed: reserve list", None) == "confirmed"
    assert g("listed Out/Doubtful", 15.0) == "confirmed"
    assert g("listed Out/Doubtful", 14.0) == "awaiting"             # Out on the report for a game already played
    assert g("listed Questionable", 15.0) == "practice" and g("did not practise", 15.0) == "practice" and g("limited in practice", 15.0) == "practice"
    assert g("listed Questionable", 14.0) == "awaiting"
    assert g("inactive 3+ games", float("nan")) == "previous" and g("unconfirmed", None) == "previous"
    assert g("rest day", 15.0) == "rest"
    assert set(bh.STATUS_GROUPS) == set(bh.GROUP_ORDER)


# ---- 03: coaching sources as the hand-kept file has them
CFG = {"season": 2026, "checked": "2026-12-18",
       "sources": {"S1": {"title": "one", "date": "2026", "url": "https://example.org/new"}, "S2": {"title": "two", "date": "2026", "url": "https://example.org/two"}},
       "teams": {"AAA": {"hc": "H", "oc": "O", "dc": "D", "stc": "S", "off": {"caller": "O", "conf": "confirmed", "src": ["S1"]},
                         "def": {"caller": "D", "conf": "reported", "src": ["S2", "S1"], "note": "new note"}}}}
SAVED = {"season": 2026, "through_week": 14, "checked": "2026-12-14", "sources": {"S1": {"title": "one", "date": "2026", "url": "https://example.org/dead"}},
         "staff": {"AAA": {"hc": "H", "oc": "O", "dc": "D", "stc": "S", "off_caller": "O", "off_conf": "confirmed", "off_note": None, "def_caller": "D",
                           "def_conf": "assumed", "def_note": "old note", "off_upcoming": None, "def_upcoming": None, "src": ["S1"]}},
         "current": {"AAA": {"off": {"since_week": None, "games": 13}, "def": {"since_week": None, "games": 13}}}, "splits": [], "league": {}, "gm": {}}


def test_saved_callers_take_sources_and_labels_from_the_hand_kept_file():
    out = callers.sync_meta(copy.deepcopy(SAVED), CFG)
    assert out["sources"] == CFG["sources"] and out["checked"] == "2026-12-18"
    s = out["staff"]["AAA"]
    assert s["src"] == ["S1", "S2"] and s["def_conf"] == "reported" and s["def_note"] == "new note"
    assert out["current"] == SAVED["current"]                       # nothing computed is touched


def test_a_different_play_caller_is_an_error_not_a_silent_update():
    other = copy.deepcopy(CFG)
    other["teams"]["AAA"]["def"]["caller"] = "Somebody Else"
    with pytest.raises(ValueError, match="run callers.py"):
        callers.sync_meta(copy.deepcopy(SAVED), other)
    changed = copy.deepcopy(CFG)
    changed["teams"]["AAA"]["def"]["changes"] = [{"from_week": 10, "caller": "D", "previous": "P"}]
    with pytest.raises(ValueError):
        callers.sync_meta(copy.deepcopy(SAVED), changed)
    later = copy.deepcopy(CFG)                                       # a change after the report's last week does not alter its figures
    later["teams"]["AAA"]["def"]["changes"] = [{"from_week": 16, "caller": "D", "previous": "P"}]
    assert callers.sync_meta(copy.deepcopy(SAVED), later)["staff"]["AAA"]["def_caller"] == "D"


def test_latest_saved_callers_match_the_hand_kept_sources():
    """The newest report's saved file carries the same links as the hand-kept file, so the published list has no stale link."""
    d = sorted((HERE.parents[1] / "reports" / "team_analytics").glob("2026_week*"))[-1]
    saved = json.loads((d / "callers.json").read_text(encoding="utf-8"))
    cfg = callers.load_callers(2026)
    assert callers.sync_meta(saved)["sources"] == cfg["sources"]
    assert saved["sources"] == cfg["sources"], f"{d.name}/callers.json is behind play_callers_2026.json: run callers.py --through-week {saved['through_week']} --sync"


def test_reported_play_callers_are_labelled():
    assert bh.caller_label("A Coach", "reported", None) == "A Coach (reported)"
    assert bh.caller_label("A Coach", "confirmed", None) == "A Coach"
    assert bh.caller_label("A Coach", "reported", 10, None, 4) == "A Coach (since wk 10, 4 games, reported)"


# ---- 04 and the game link: the template
def test_template_wraps_quarterback_labels_and_reads_a_game_from_the_link():
    t = (HERE / "template.html").read_text(encoding="utf-8")
    assert 'table class="mt qb"' in t and "table.qb td:first-child > small { display: block" in t
    assert 'new URLSearchParams(location.search).get("game")' in t
    assert "linkGame && GBY[linkGame] ? linkGame : savedGame && GBY[savedGame] ? savedGame : GAMES[0].id" in t      # link, then memory, then first game
    assert "data-copy-game" in t
