"""The short version of the page (2026-12-16): the three findings at the top, the summary that opens each game, UK kickoff
times, gaps in points, and the split between mismatches that passed the 2021-25 backtest and season splits that did not.

Nothing here adds a statistic. It converts figures the report already has, and decides what is shown first, what is
collapsed and what is only listed under "Checked, nothing to flag".

Rules:
* A main mismatch is one of the four headline measures that passed the backtest (passing, the run game, pass rush against
  protection, big passing plays) with a gap of NOTABLE or more. Gaps from SHOW_MIN up to NOTABLE were right less often, so
  they are listed separately; gaps under SHOW_MIN (barely better than a coin) are not listed; everything untested is
  labelled as such. Every sentence that quotes a rate for a gap size comes from gap_text(), so a rate cannot be attached
  to the wrong size (2026-12-18: the page had given the under-0.5 rate to gaps of 0.5 to 1.0).
* A play-calling tendency is labelled only from TENDENCY_MIN games under the person who calls the plays now.
* A historical group with fewer than SMALL_GROUP games is marked as a small sample.
"""
from __future__ import annotations

import datetime as dt
import json
import math
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

HERE = Path(__file__).resolve().parent
ET, UK = ZoneInfo("America/New_York"), ZoneInfo("Europe/London")
TENDENCY_MIN = 4          # games under the current play-caller before a tendency is labelled
SMALL_GROUP = 30          # games in a historical group before its average is worth reading
SHOW_MIN = 0.5            # a tested gap smaller than this is not listed
NEW_CALLER_GAMES = 6      # a play-caller this new is mentioned in the game summary
BODY_ORDER = ["before noon", "noon-3pm", "3-6pm", "6-9pm", "9pm or later"]      # kickoff on the away team's own clock
# which rule-based findings (build_html.find_mismatches) rest on a measure that passed the backtest
TESTED_KINDS = {"Rushing offence vs run defence": "epa_rush", "Passing offence vs pass defence": "epa_db",
                "Strong protection vs weak pass rush": "pressure", "Weak protection vs elite pass rush": "pressure",
                "Explosive passing vs deep-ball vulnerability": "expl_pass"}
UNIT = {"epa_db": "dropbacks", "epa_rush": "designed runs", "pressure": "dropbacks", "expl_pass": "attempts"}


# ------------------------------------------------------------------------------------------------ kickoff times
def kickoff(gameday, gametime) -> dict:
    """Kickoff in UK time first, with Eastern time after it. The US day is named when it differs (late games)."""
    try:
        k = dt.datetime.strptime(f"{gameday} {gametime}", "%Y-%m-%d %H:%M").replace(tzinfo=ET)
    except (ValueError, TypeError):
        return {"uk": "time not set", "et": "", "text": f"{gameday}, time not set"}
    u = k.astimezone(UK)
    uk = f"{u:%a} {u.day} {u:%b}, {u:%H:%M} UK"
    et = f"{k:%H:%M} ET" if u.date() == k.date() else f"{k:%a} {k:%H:%M} ET"
    return {"uk": uk, "et": et, "text": f"{uk} ({et})"}


def kickoff_utc(gameday, gametime) -> str | None:
    """Kickoff as a UTC timestamp, so the page can tell a game that has been played from one still to come."""
    try:
        k = dt.datetime.strptime(f"{gameday} {gametime}", "%Y-%m-%d %H:%M").replace(tzinfo=ET)
    except (ValueError, TypeError):
        return None
    return k.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# ------------------------------------------------------------------------------------------------ points
def volumes(T: pd.DataFrame) -> dict:
    """League-average plays per team and game, to turn expected points per play into points per game."""
    g = T.games.sum()
    return {"epa_db": float(T.off_dropbacks.sum() / g), "epa_rush": float(T.off_rushes.sum() / g)}


def edge_points(key: str, score: float, kept: float, vol: dict, ETG: dict | None) -> float | None:
    """What one unit gap comes to in a game. Passing and the run game: expected points per play against a league matchup,
    times a normal number of plays. That is expected points for the unit, not a share of the final margin: in the 2021-25
    look-back the passing gap added nothing to the margin beyond the overall gap and the run-game gap did not lower the
    error (edge_targets.json). Big passing plays: the points each 1.0 added to that offence's score in 2021-25. Pass rush
    has no points figure of its own: it works through the passing gap."""
    if key in vol:
        return abs(kept) * vol[key]
    r = ((ETG or {}).get("measures", {}).get(key) or {}).get("points") or {}
    return abs(score) * r["coef_per_unit"] if r.get("passes") else None


def years(y) -> str:
    """[2021, 2025] -> '2021-25'."""
    return f"{y[0]}-{str(y[1])[-2:]}"


def pts(v: float) -> str:
    """'about 4 points', 'about 1 point', 'under a point'."""
    n = round(abs(v))
    return "under a point" if n < 1 else f"about {n} point{'' if n == 1 else 's'}"


def xpts(v: float) -> str:
    """'about 10 expected points', 'about 1 expected point', 'under 1 expected point'."""
    n = round(abs(v))
    return "under 1 expected point" if n < 1 else f"about {n} expected point{'' if n == 1 else 's'}"


def edge_points_text(e: dict) -> str:
    """The figure beside a unit gap, worded so that it cannot be read as a margin."""
    if e.get("pts") is None:
        return "no separate points figure: it works through the passing gap"
    if e.get("m") in ("epa_db", "epa_rush"):
        return f"{xpts(e['pts'])} for that unit, not a margin"
    return f"{pts(e['pts'])} on that offence's score"


# ------------------------------------------------------------------------------------------------ the record by gap size
MEASURE_WORD = {"epa_db": "passing", "epa_rush": "run-game", "pressure": "pass-rush", "expl_pass": "big-play passing"}


def gap_record(CAL: dict | None) -> dict | None:
    """How often a headline gap pointed the right way, by size, as counts. `back` is the look-back over every season the
    calibration was fitted on, so those seasons also sized the gaps. `fwd` sizes each season's gaps with the scale and
    calibration of earlier seasons only. None when the calibration file has no record for the middle size."""
    E = (CAL or {}).get("edges") or {}
    if E.get("mid_cases") is None:
        return None
    three = lambda e: {k: {"hits": e[f"{k}_hits"], "cases": e[f"{k}_cases"], "right": e[f"{k}_right"]} for k in ("notable", "mid", "small")}   # noqa: E731
    F = CAL.get("forward_edges")
    return {"lo": E["small"], "hi": E["notable"], "years": years(CAL["fitted_on"]), "back": three(E),
            "by": {"notable": E["notable_by_measure"], "mid": E["mid_by_measure"]},
            "fwd": three(F) if F else None, "fwd_by": {"notable": F["notable_by_measure"], "mid": F.get("mid_by_measure") or {}} if F else None,
            "fwd_years": years([F["seasons"][0], F["seasons"][-1]]) if F else None}


def band(g: dict, score: float) -> str:
    """The size a gap score belongs to: 'notable' from `hi` up, 'mid' from `lo` up to but not including `hi`, else 'small'.
    Exactly `lo` is mid and exactly `hi` is notable, as in backtest_matchups.edge_record."""
    s = abs(score)
    return "notable" if s >= g["hi"] else "mid" if s >= g["lo"] else "small"


def size_words(g: dict, b: str) -> str:
    lo, hi = f"{g['lo']:.1f}", f"{g['hi']:.1f}"
    return {"notable": f"{hi} or more", "mid": f"{lo} to under {hi}", "small": f"under {lo}"}[b]


def of_cases(r: dict) -> str:
    """'236 of 355 cases (66%)'."""
    return f"{r['hits']:,} of {r['cases']:,} cases ({r['right']:.0%})"


def row_record(g: dict | None, m: str, score: float) -> str | None:
    """The track record printed under one gap: the record of its own measure at its own size (the pooled record for the
    smallest size, which has none by measure)."""
    if not g:
        return None
    b = band(g, score)
    r = g["back"]["small"] if b == "small" else (g["by"][b].get(m) or {})
    if not r.get("cases"):
        return None
    what = "Headline gaps" if b == "small" else f"{MEASURE_WORD.get(m, m).capitalize()} gaps of"
    # The forward record leads (final outside review, 2026-12-19): each season sized with earlier seasons only, so nothing in it
    # had seen the games it is scored on. The look-back follows, with its years, because the same seasons sized those gaps.
    f = None
    if g.get("fwd"):
        f = g["fwd"]["small"] if b == "small" else ((g.get("fwd_by") or {}).get(b) or {}).get(m)
    if f and f.get("cases"):
        return (f"{what} {size_words(g, b)} went the right way for that unit in {of_cases(f)} when each season was sized with earlier seasons only "
                f"({g['fwd_years']}), and in {of_cases(r)} looking back at {g['years']}.")
    return f"{what} {size_words(g, b)} went the right way for that unit in {of_cases(r)}, looking back at {g['years']}."


def gap_text(CAL: dict | None) -> dict:
    """The sentences that quote a rate for a gap size, for the page, the game files and the Method section."""
    g = gap_record(CAL)
    if not g:
        return {}
    b, y, hi = g["back"], g["years"], f"{g['hi']:.1f}"
    out = {"bands": (f"Looking back at {y}, gaps of {size_words(g, 'notable')} went the right way for that unit in {of_cases(b['notable'])}, gaps of "
                     f"{size_words(g, 'mid')} in {of_cases(b['mid'])}, and gaps {size_words(g, 'small')} in {of_cases(b['small'])}, barely better than a coin."),
           "mid_note": (f"The same four tested measures, with a gap under {hi}. Looking back at {y}, gaps of {size_words(g, 'mid')} went the right way for the "
                        f"unit {b['mid']['right']:.0%} of the time ({b['mid']['hits']:,} of {b['mid']['cases']:,}), against {b['notable']['right']:.0%} at {hi} or more "
                        f"and {b['small']['right']:.0%} {size_words(g, 'small')}. Each gap shows the record for its own measure and size."),
           "mid_head": (f"same measures, under {hi}; gaps of {size_words(g, 'mid')} were right {b['mid']['right']:.0%} of the time looking back at {y}, "
                        f"gaps {size_words(g, 'small')} {b['small']['right']:.0%}"),
           "largest": (f"gaps of {size_words(g, 'mid')} went the right way {b['mid']['right']:.0%} of the time looking back at {y}, "
                       f"against {b['notable']['right']:.0%} at {hi} or more"),
           "lookback": "These counts are a look-back: the same seasons set the calibration that sizes each gap."}
    if g["fwd"]:
        f, fy = g["fwd"], g["fwd_years"]
        out["forward"] = (f"Sizing each season's gaps with the scale and calibration of earlier seasons only ({fy}), the record was "
                          f"{of_cases(f['notable'])} at {size_words(g, 'notable')}, {of_cases(f['mid'])} at {size_words(g, 'mid')} and "
                          f"{of_cases(f['small'])} {size_words(g, 'small')}.")
        # the forward record leads wherever a rate is quoted; the look-back follows with its years
        out["mid_note"] = (f"The same four tested measures, with a gap under {hi}. Sized with earlier seasons only ({fy}), gaps of {size_words(g, 'mid')} went "
                           f"the right way for the unit {f['mid']['right']:.0%} of the time ({f['mid']['hits']:,} of {f['mid']['cases']:,}), against "
                           f"{f['notable']['right']:.0%} at {hi} or more and {f['small']['right']:.0%} {size_words(g, 'small')}. Looking back at {y} the three "
                           f"rates were {b['mid']['right']:.0%}, {b['notable']['right']:.0%} and {b['small']['right']:.0%}. Each gap shows the record for its own "
                           "measure and size.")
        out["mid_head"] = (f"same measures, under {hi}; sized with earlier seasons only ({fy}), gaps of {size_words(g, 'mid')} were right "
                           f"{f['mid']['right']:.0%} of the time and gaps {size_words(g, 'small')} {f['small']['right']:.0%}; looking back at {y}, "
                           f"{b['mid']['right']:.0%} and {b['small']['right']:.0%}")
        out["largest"] = (f"sized with earlier seasons only ({fy}), gaps of {size_words(g, 'mid')} went the right way {f['mid']['right']:.0%} of the time, "
                          f"against {f['notable']['right']:.0%} at {hi} or more")
        out["lookback"] = ("The look-back rates come from the same seasons that set the calibration that sizes each gap, so the forward record, which "
                           "sizes each season with earlier seasons only, is the fairer test.")
        out["bands"] = (f"Sized with earlier seasons only ({fy}), gaps of {size_words(g, 'notable')} went the right way for that unit in "
                        f"{of_cases(f['notable'])}, gaps of {size_words(g, 'mid')} in {of_cases(f['mid'])}, and gaps {size_words(g, 'small')} in "
                        f"{of_cases(f['small'])}, barely better than a coin. Looking back at {y} the three rates were {b['notable']['right']:.0%}, "
                        f"{b['mid']['right']:.0%} and {b['small']['right']:.0%}.")
    return out


def margin_weak(m: str, ETG: dict | None) -> bool:
    """A measure that passed the range rule for the margin without lowering the error of the look-back: a weak signal."""
    r = ((ETG or {}).get("measures") or {}).get(m, {}).get("margin")
    return bool(r and r["passes"] and r["oos_mae_with"] >= r["oos_mae_without"])


def margin_clause(m: str, ETG: dict | None, when: bool = True) -> str:
    """What the 2021-25 look-back says a unit gap adds to the final margin beyond the two teams' overall gap."""
    r = ((ETG or {}).get("measures") or {}).get(m, {}).get("margin")
    if not r:
        return ""
    y, w = (f"in {years(ETG['fitted_on'])}, " if when else ""), MEASURE_WORD.get(m, m)
    if not r["passes"]:
        return f"{y}{w} gaps added nothing reliable to the final margin beyond the two teams' overall gap"
    if margin_weak(m, ETG):
        return (f"{y}{w} gaps added about {r['coef_per_unit']:.1f} points of margin per 1.0 beyond the overall gap, but the error did not fall "
                f"with it ({r['oos_mae_without']:.3f} without, {r['oos_mae_with']:.3f} with), so that is weak")
    return f"{y}{w} gaps added about {r['coef_per_unit']:.1f} points of margin per 1.0 beyond the overall gap"


CORRECTIONS = ["2026-12-18", "2026-12-19", "2026-12-20", "2026-12-30"]      # dates of the correction notes in corrections() below
FINAL_REVIEW_NOTE = "20 December 2026"          # the day the final-review fixes were published
REFEREE_NOTE = "30 December 2026"               # the day the referee fix was published


def corrections(CAL: dict | None) -> str:
    """Dated correction notes for the Method section. A published figure is never changed silently."""
    g = gap_record(CAL)
    if not g:
        return ""
    b = g["back"]
    return ("<p><b>Correction, 18 December 2026.</b> An outside review found a mislabelled figure. From 17 December this page said that gaps of "
            f"{g['lo']:.1f} to {g['hi']:.1f} were right {b['small']['right']:.0%} of the time ({b['small']['cases']:,} cases). That figure is the record of gaps "
            f"under {g['lo']:.1f}. Gaps of {size_words(g, 'mid')} were right {b['mid']['right']:.0%} of the time ({b['mid']['hits']:,} of {b['mid']['cases']:,}), "
            "from the same data. The same review led to three changes of wording, with no number changed: a unit's expected points are no longer described as "
            "points 'worth' to a team, because they are not a margin; the test against final scores is called a look-back, because the calibration behind its gap "
            "scores was fitted on the same seasons; and the run game's small effect on the margin carries its warning wherever it is mentioned. The two checks of the "
            "calibration now fit their scale inside each training fold (it had been fitted on all seasons first); the result is the same, an improvement on "
            f"{CAL['improved']} of {CAL['measures']} measures leaving each season out and {CAL['forward_improved']} of {CAL['measures']} going forward. No gap score, "
            "rating or ranking on the page changed.</p>"
            "<p><b>Correction, 19 December 2026.</b> A second outside review, checked against the code, led to four changes of wording. No gap score, "
            "rating, ranking or count changed. A run-game gap had been headed with both units (for example \"run defence over run game\") although this "
            "season's run defences carry no weight in the estimate, so the gap describes the offence alone; the headline now names only the unit behind the "
            "gap, and any gap that rests almost wholly on one unit says so. 'Confirmed absences' had covered the reserve list, an Out or Doubtful from the report "
            "for a game already played, and three straight inactive games; each absence now carries one of four labels (confirmed out, practice report, "
            "previous absence, awaiting update), and the totals are called regulars counted as out. The source for Seattle's defensive play-caller, corrected in "
            "the data on 18 December, had not reached this page's source list, which showed the dead link until this date; the list is now read from the "
            "hand-kept file at every build, and a play-caller known from preview coverage is labelled 'reported'. A quarterback's name and labels no longer "
            "share one line, which could take over half the width of a small tablet.</p>"
            f"<p><b>Correction, {FINAL_REVIEW_NOTE}.</b> A final outside review of the week 15 page, checked against the code, found the errors below. No "
            "rating, ranking, gap score, calibration or matchup expectation changed. "
            "<i>Games played.</i> A player's games were the larger of his games with a target and his games with a carry, not the games with either, so 43 "
            "of 562 players had one to three games too few. That count sits in the Games column of the usage tables and under the expected touchdowns "
            "'a game' in each matchup, so those per-game figures were too high for those players; they are now divided by the right count. "
            "<i>Players who had left.</i> 34 players who had left a club carried no status in its usage table, and five of them were named among their old "
            "club's best scoring chances or in its workload watch. They are now marked as having left and are never listed as an option. "
            "<i>Doubtful.</i> A player listed Doubtful was labelled 'Confirmed out' (two players in week 15). He is still counted as out, as before, and is "
            "now labelled Doubtful wherever he is named. "
            "<i>Quarterbacks.</i> Panels had read a quarterback's availability from different sources, so one game could say a quarterback on the reserve list "
            "'will not play' under a note saying he would start if activated, and name a starter flatly where the position was not settled. Every panel now "
            "takes it from one reading of the hand-kept news, the roster and the injury report. "
            "<i>Notes on a gap.</i> 'What could cancel it' had mixed notes that work against the favoured unit with notes that support it and notes about "
            "how far the figures can be trusted; they are now three separate lists. "
            "<i>Workload wording.</i> The method had said most of the fall after a jump in workload was 'players not playing'. A game with no carry or target "
            "cannot show that a player did not take part, and the text now says so. "
            "<i>Display.</i> The forward record (each season sized with earlier seasons only) now leads wherever a track record is quoted, with the look-back "
            "after it; the game in the page address follows a game opened from another section; and a finished game shows its final score beside the "
            "pregame analysis, which uses no result from that game.</p>"
            f"<p><b>Correction, {REFEREE_NOTE}.</b> For games already played, the referee came from the nflverse schedule, and from the NFL game book only "
            "where the schedule had no name. The two name different referees in four games of 2024-25: NO at DAL (week 2, 2024), PHI at CIN (week 8, 2024), "
            "BAL at LAC (week 12, 2024) and NYG at NE (week 13, 2025). The game book, written after the game, is now used first. In three of the four the "
            "rest of the crew supports it. In PHI at CIN the crew was John Hussey's usual one and the game book names Scott Novak, so that change rests on "
            "the game book alone. Seven referees' 2024-25 averages moved, none by more than 0.3 accepted penalties a game; the largest change is Shawn "
            "Smith's, from 12.6 to 12.3. No team rating, ranking, gap score or matchup expectation uses these figures.</p>")


def game_points(F: dict, a: str, h: str, neutral: bool, ETG: dict | None) -> dict | None:
    """The overall efficiency gap between the two teams as a score and in points, then with home field added."""
    if not ETG or (F.get(a) or {}).get("epa_play") is None or (F.get(h) or {}).get("epa_play") is None:
        return None
    b = ETG["base"]
    gap = F[h]["epa_play"] - F[a]["epa_play"]
    gp, home = gap * b["margin_per_unit_gap"], 0.0 if neutral else b["home_field"]
    tot = gp + home
    # error of the gap alone in the look-back: each season is left out of the points fit in turn, but the gap scores use a
    # calibration fitted on all of those seasons, so no season is unseen
    miss = round(ETG["measures"]["epa_db"]["margin"]["oos_mae_without"])
    y = ETG["fitted_on"]
    lead = h if gap >= 0 else a
    fav = h if tot >= 0 else a
    head = ("Nothing between them: the numbers put the teams within a point." if abs(tot) < 1 else
            f"The numbers favour {fav} by {pts(tot)}.")
    why = (f"Set each offence against the defence it faces and {lead} comes out ahead, with a gap score of {abs(gap):.2f} (0 is level). In {years(y)} "
           f"a gap that size was worth {pts(gp)} on the scoreboard"
           + (". Neutral site, so no home advantage is added." if neutral else
              f", and playing at home was worth {pts(home)}, which {'adds to it' if lead == h else 'goes the other way'} here."))
    limit = (f"This is a conversion of past results, not a forecast: it misses a typical game by about {miss} points, and it does not know who is "
             "injured or which quarterback starts.")
    return {"fav": None if abs(tot) < 1 else fav, "total": round(abs(tot), 1), "gap": round(abs(gap), 2), "gap_fav": lead, "gap_pts": round(abs(gp), 1),
            "home_pts": round(home, 1), "head": head, "why": why, "limit": limit,
            "short": "level" if abs(tot) < 1 else f"{fav} by {pts(tot).replace('points', 'pts').replace('point', 'pt')}"}


# ------------------------------------------------------------------------------------------------ mismatches
# A gap score adds an offence's kept effect to a defence's. When one of the two supplies under a tenth of it, the gap is about
# the other unit, and the evidence says so. When the side that adds nothing has no weight at all (a measure with no reliable
# team-to-team signal on that side), the headline names the other unit only, so the page does not credit or blame it (outside
# review, 2026-12-19: in week 15 every run defence kept a weight of zero, yet four headlines read "X run defence over Y run game").
ONE_SIDED = 0.10
UNIT_NAME = {("epa_db", "off"): "passing", ("epa_db", "def"): "pass defence", ("epa_rush", "off"): "run game", ("epa_rush", "def"): "run defence",
             ("pressure", "off"): "pass protection", ("pressure", "def"): "pass rush", ("expl_pass", "off"): "big-play passing",
             ("expl_pass", "def"): "deep defence"}
# (measure, the unit behind the gap) -> the headline when that unit has done well, and when it has done badly
SOLO = {("epa_db", "off"): ("{t} has passed the ball well", "{t} has struggled to pass the ball"),
        ("epa_db", "def"): ("{t} has defended the pass well", "{t} has struggled to defend the pass"),
        ("epa_rush", "off"): ("{t} has run the ball well", "{t} has struggled to run the ball"),
        ("epa_rush", "def"): ("{t} has defended the run well", "{t} has struggled to defend the run"),
        ("pressure", "off"): ("{t} has protected its quarterback well", "{t} has struggled to protect its quarterback"),
        ("pressure", "def"): ("{t} has pressured quarterbacks often", "{t} has rarely pressured quarterbacks"),
        ("expl_pass", "off"): ("{t} has hit big passing plays often", "{t} has rarely hit big passing plays"),
        ("expl_pass", "def"): ("{t} has prevented big passing plays", "{t} has allowed big passing plays")}


def driver(e: dict) -> str | None:
    """'off' or 'def' when that unit supplies nearly all of a gap score, else None. `z_off` and `z_def` are the two kept
    effects the score adds up (build_html.mismatches); an edge without them is treated as two-sided."""
    zo, zd = e.get("z_off"), e.get("z_def")
    if zo is None or zd is None:
        return None
    a, b = abs(zo), abs(zd)
    if a + b == 0:
        return None
    return "off" if b < ONE_SIDED * (a + b) else "def" if a < ONE_SIDED * (a + b) else None


def solo(e: dict) -> str | None:
    """The driver when the other unit keeps no weight at all, so nothing in its record enters the gap; else None."""
    d = driver(e)
    return d if d and not e.get("w_def" if d == "off" else "w_off") else None


def driver_note(e: dict) -> str:
    """Says so when a gap rests on one unit; build_html adds it to the gap's evidence, so it shows wherever the gap does."""
    d = driver(e)
    if not d:
        return ""
    o = "def" if d == "off" else "off"
    own, other = f"{e[d]}'s {UNIT_NAME[(e['m'], d)]}", f"{e[o]}'s {UNIT_NAME[(e['m'], o)]}"
    if solo(e):
        return (f"; the gap comes from {own} alone: {other} carries no weight in the estimate (no reliable team-to-team signal this season), "
                "so its figure is context only")
    return f"; nearly all of this gap comes from {own}: {other} is close to the league average once its opponents are counted"


def title(e: dict, nm: dict | None = None, poss: bool = False) -> str:
    """The gap in words, with the unit it favours first. When the other unit has no weight in the estimate (solo), only
    the unit behind the gap is named. `nm` gives names to use instead of team codes; `poss` says they are possessives."""
    nm = nm or {}
    o, d, k, off = nm.get(e["off"], e["off"]), nm.get(e["def"], e["def"]), e["m"], e["favours"] == e["off"]
    dr = solo(e)
    if dr:
        t, good = (o, off) if dr == "off" else (d, not off)
        if poss:
            return f"{t} {UNIT_NAME[(k, dr)]}, which has {'been strong' if good else 'struggled'}"
        return SOLO[(k, dr)][0 if good else 1].format(t=t)
    return {"epa_db": (f"{o} passing over {d} pass defence", f"{d} pass defence over {o} passing"),
            "epa_rush": (f"{o} run game over {d} run defence", f"{d} run defence over {o} run game"),
            "pressure": (f"{o} pass protection over {d} pass rush", f"{d} pass rush over {o} protection"),
            "expl_pass": (f"{o} big passing plays over {d} deep defence", f"{d} deep defence over {o} big passing plays")}[k][0 if off else 1]


FACTOR_HEADS = (("supports", "What supports it"), ("weakens", "What could weaken it"), ("uncertain", "What is uncertain"))


def factor_groups(factors: list[dict]) -> list[dict]:
    """A gap's notes in three groups, in a fixed order, empty groups left out: what points the same way as the gap, what works
    against the favoured unit, and what says how far to trust the figures (build_html.find_mismatches tags each note)."""
    out = []
    for k, head in FACTOR_HEADS:
        items = [x["t"] for x in factors if x["k"] == k]
        if items:
            out.append({"k": k, "head": head, "items": items})
    return out


def split_mismatches(edges: list[dict], findings: list[dict], player_rows: list[str], CAL: dict | None, notable: float) -> dict:
    """Sort a game's gaps into main (tested and big enough), small (tested, under the line) and untested."""
    right = {m: r["right"] for m, r in (((CAL or {}).get("edges") or {}).get("notable_by_measure") or {}).items()}
    grec = gap_record(CAL)
    main, small, untested = [], [], []
    used = set()
    for e in sorted(edges, key=lambda x: -abs(x["score"])):
        f = next((x for x in findings if TESTED_KINDS.get(x["kind"]) == e["m"] and x["offence"] == e["off"] and x["favours"] == e["favours"]), None)
        size = abs(e["score"])
        if size < SHOW_MIN and f is None:
            continue
        row = {"title": title(e), "favours": e["favours"], "score": round(size, 2), "pts": edge_points_text(e), "evidence": e["detail"],
               "conf": e["conf"], "n": f"{e['n_off']:,} / {e['n_def']:,} {UNIT[e['m']]}", "m": e["m"], "off": e["off"], "def": e["def"]}
        if solo(e):
            row["solo"] = True                                       # the title names one unit, so the page says whom the gap favours
        rec = row_record(grec, e["m"], size)
        if rec:
            row["record"] = rec
        if f:
            used.add(id(f))
            row.update(mechanism=f["mechanism"], neutralisers=[n for n in f["neutralisers"] if "deep" not in n.lower()],
                       factors=factor_groups([x for x in f.get("factors", []) if "deep" not in x["t"].lower()]))
            if e["m"] == "epa_db" and f.get("specific"):
                row["qb"] = f["specific"]
            if e["m"] == "epa_rush" and f.get("specific"):          # inside/outside runs: a season split, never tested
                untested.append(f"Inside and outside runs. {f['specific'].replace('Not supported: ', '').replace('Supported: ', '')}")
            if e["m"] == "expl_pass":                                # deep throws by air yards: never tested
                untested.append(f"Deep throws. {f['evidence']}" + (f" {f['specific']}" if f.get("specific") else ""))
        if size >= notable:
            if right.get(e["m"]):
                row["right"] = f"{right[e['m']]:.0%}"
            main.append(row)
        else:
            small.append(row)
    for f in findings:
        if id(f) in used:
            continue
        if f["kind"] in TESTED_KINDS:                                # its ranks met the old rule, but the tested gap is the other way or tiny
            continue
        untested.append(f"{f['kind']} ({f['offence']} offence, {f['defence']} defence; leans {f['favours']}). {f['evidence']} "
                        + " ".join(f["neutralisers"]))
    return {"main": main, "small": small, "untested": untested + list(player_rows)}


# ------------------------------------------------------------------------------------------------ play-callers
def caller_games(T: pd.DataFrame, t: str, side: str) -> int | None:
    """Games under the person who calls the plays now; None when nobody changed this season."""
    if str(T.loc[t].get(f"{side}_caller_weeks", "all")) == "all":
        return None
    n = T.loc[t].get(f"c_{side}_games")
    return None if n is None or pd.isna(n) else int(n)


def enough_games(T: pd.DataFrame, t: str, side: str) -> bool:
    n = caller_games(T, t, side)
    return n is None or n >= TENDENCY_MIN


def games_word(n: int) -> str:
    return f"{n} game{'' if n == 1 else 's'}"


def caller_lines(T: pd.DataFrame, t: str) -> list[str]:
    out = []
    for side, unit in (("off", "offence"), ("def", "defence")):
        n = caller_games(T, t, side)
        if n is not None and n <= NEW_CALLER_GAMES:
            who = str(T.loc[t, f"{side}_caller"]).split(" (")[0]
            out.append(f"{who} has called the {t} {unit} for {games_word(n)}"
                       + ("; too few to label its play-calling." if n < TENDENCY_MIN else "."))
    return out


# ------------------------------------------------------------------------------------------------ quarterback watch
def load_watch(season: int, week: int, named: dict | None = None) -> dict:
    """Quarterbacks whose status is open, hand-kept with sources in qb_news_<season>.json under 'watch'. A team with a
    named or expected starter in the same file is settled, so its note is dropped."""
    f = HERE / f"qb_news_{season}.json"
    if not f.exists():
        return {}
    j = json.loads(f.read_text(encoding="utf-8"))
    named = j.get("weeks", {}).get(str(week), {}) if named is None else named
    return {t: w for t, w in j.get("watch", {}).get(str(week), {}).items() if t not in named}


def watch_note(t: str, w: dict, rows: list[dict], Q: pd.DataFrame, total: int) -> dict:
    """The note as the page shows it: what is known, what it means for this report's numbers, and where it comes from.
    `rows` are the team's quarterbacks (context.json) and `total` the team's dropbacks this season."""
    team = {r["name"]: int(r.get("dropbacks") or 0) for r in rows}

    def drop(name):
        if name in team:
            return team[name]
        r = Q[(Q.name_full == name) & (Q.teams == t)]
        return int(r.dropbacks.sum()) if len(r) else 0
    n, k = drop(w["next"]), drop(w["player"])
    if k >= 0.8 * total:
        mean = f"{t}'s passing figures describe {w['player']}: he has {k} of the team's {total} dropbacks. "
    else:
        mean = f"{w['player']} has {k} of the {total} dropbacks behind {t}'s passing figures. "
    mean += (f"{w['next']} has none, so there is nothing of his own to judge." if not n else
             f"{w['next']} has {n}" + (", too few to judge him by." if n < 30 else "."))
    return {"team": t, "player": w["player"], "next": w["next"], "text": w["text"], "means": mean,
            "sources": [{"who": s["who"], "when": short_date(s["when"]), "url": s["url"]} for s in w["sources"]]}


def short_date(s: str) -> str:
    """'2026-12-16 19:14 UTC' -> '16 Dec, 19:14 UTC'."""
    try:
        d = dt.date.fromisoformat(s[:10])
    except ValueError:
        return s
    rest = s[10:].strip()
    return f"{d.day} {d:%b}" + (f", {rest}" if rest else "")


# ------------------------------------------------------------------------------------------------ the game summary
def route_text(side: dict) -> str | None:
    """'Best route: wide receivers (180 yards expected, league 149). Hardest: the run game (81 ...).'"""
    from position_plan import LEAN, ROUTE, ROUTE_MIN_YDS
    rt = [r for r in side["rows"] if r["g"] == "route" and r.get("exp") is not None]
    if not rt:
        return None
    best, worst = max(rt, key=lambda r: r["z"]), min(rt, key=lambda r: r["z"])
    far = lambda r: abs(r["exp"] - r["lg"]) >= ROUTE_MIN_YDS   # noqa: E731
    num = lambda r: f"({r['exp']:.0f} yards expected, league {r['lg']:.0f})"   # noqa: E731
    bits = []
    if best["z"] >= LEAN and far(best):
        bits.append(f"Best route: {ROUTE[best['m']]} {num(best)}.")
    if worst["z"] <= -LEAN and far(worst):
        bits.append(f"Hardest: {ROUTE[worst['m']]} {num(worst)}.")
    return " ".join(bits) if bits else None


def weather_text(w: dict | None) -> str | None:
    """Weather is in the summary only when it could matter: rain, snow or a strong wind."""
    if not w or w.get("kind") == "indoors" or not w.get("text"):
        return None
    said = w["text"].split(" (National")[0].split(" (Open-Meteo")[0].rstrip(".") + "."
    wet = any(k in said.lower() for k in ("rain", "snow"))
    return said if wet or (w.get("wind") or 0) >= 15 else None


def summary(a: str, h: str, gp: dict | None, mis: dict, plan: dict | None, out: dict, qb_changes: list[str], callers: list[str],
            wx: dict | None, notable: float, CAL: dict | None = None) -> dict:
    """The lines that open a game: at most one per topic, and no line for a topic with nothing to say."""
    L = []
    if mis["main"]:
        L.append(["Biggest mismatches", [f"{m['title']} ({m['pts']}; score {m['score']:.2f})" for m in mis["main"][:3]]])
    elif mis["small"]:
        s = mis["small"][0]
        g = gap_record(CAL)
        tail = f"; {gap_text(CAL)['largest']}" if g and band(g, s["score"]) == "mid" else ""
        big = f"The largest, at {s['score']:.2f}, is that {s['title']}" if s.get("solo") else f"The largest is {s['title']}, at {s['score']:.2f}"
        L.append(["Biggest mismatches", [f"No gap reaches {notable:.1f}, the line for a main mismatch. {big}{tail}."]])
    for s in (plan or {}).get("sides", []):
        r = route_text(s)
        if r:
            L.append([f"{s['off']} with the ball", [r]])
    miss = [f"{t}: {x}" for t in (a, h) for x in out.get(t, [])]
    if miss:
        L.append(["Newly out", miss])
    if qb_changes:
        L.append(["Quarterbacks", qb_changes])
    if callers:
        L.append(["New play-callers", callers])
    w = weather_text(wx)
    if w:
        L.append(["Weather", [w]])
    return {"points": gp, "lines": L}


# ------------------------------------------------------------------------------------------------ the three findings
def findings(T: pd.DataFrame, mm: list[dict], STREAKS: dict | None, CAL: dict | None, week: int, ETG: dict | None = None) -> list[dict]:
    """Three plain-English findings for the top of the page, each with the section that shows it."""
    nm = T.team_name.to_dict()
    nick = {t: "the " + str(n).split()[-1] for t, n in nm.items()}                    # 'the Broncos'
    out = []
    o = T.rating_pg.sort_values(ascending=False)
    t = list(o.index[:3])
    out.append({"h": f"The {nm[t[0]]} have been the best team.",
                "p": f"Allowing for who they've played, they have been about {o.iloc[0]:.0f} points a game better than an average team. "
                     f"Next are the {nm[t[1]]} (about {o.iloc[1]:.0f}) and the {nm[t[2]]} (about {o.iloc[2]:.0f}).",
                "link": "#rankings", "lt": "All 32 teams ranked"})
    lk = T.luck_index.sort_values()
    lo, hi = lk.index[0], lk.index[-1]
    w = lambda v, x: f"about {max(round(abs(v)), 1)} {x} win{'' if round(abs(v)) <= 1 else 's'}"   # noqa: E731
    out.append({"h": f"The {nm[hi]}' record flatters them; the {nm[lo]}' hides how well they've played.",
                "p": f"{nick[hi].capitalize()[:4]}{nick[hi][4:]} are {T.record[hi]}, and {T.one_score[hi]} in close games: {w(lk.iloc[-1], 'more')} than their play "
                     f"earned. {nick[lo].capitalize()[:4]}{nick[lo][4:]} are {T.record[lo]}, and {T.one_score[lo]} in close games: {w(lk.iloc[0], 'fewer')}."
                     + (f" In {years(STREAKS['fitted_on'])}, that kind of luck did not carry on." if STREAKS else ""),
                "link": "#luck", "lt": "Luck and close games"})
    best = None
    for g in mm:
        for e in g["all"]:
            if best is None or abs(e["score"]) > abs(best[0]["score"]):
                best = (e, g["game"])
    if best:
        e, game = best
        ttl = title(e, {t: n + "'" for t, n in nick.items()}, poss=True)
        fav, m = nick[e["favours"]] + "'", e["m"]
        if e.get("pts") is not None and m in ("epa_db", "epa_rush"):
            size = f"Over a normal game's {UNIT[m]} it comes to {xpts(e['pts'])} in {fav} favour, against an average matchup. "
        elif e.get("pts") is not None:
            size = f"In {years(ETG['fitted_on'])} a gap this size went with {pts(e['pts'])} on that offence's score. " if ETG else ""
        else:
            size = ""
        mc = margin_clause(m, ETG)
        rec = row_record(gap_record(CAL), m, e["score"])
        out.append({"h": f"The biggest mismatch of week {week} is {ttl}.",
                    "p": size + ("That is a figure for one unit, not an estimate of the final margin" + (f": {mc}. " if mc else ". "))
                         + (rec or ""),
                    "link": "#matchups", "lt": f"All week {week} matchups", "game": game})
    return out


# ------------------------------------------------------------------------------------------------ historical groups
def order_study(study: dict) -> dict:
    """Body-clock groups in time order, and every group with fewer than SMALL_GROUP games marked."""
    s = dict(study)
    for k in ("by_dir_slot", "by_body_clock", "rest"):
        s[k] = [{**r, "small": r["n"] < SMALL_GROUP} for r in s.get(k) or []]
    s["by_body_clock"].sort(key=lambda r: BODY_ORDER.index(r["group"]) if r["group"] in BODY_ORDER else len(BODY_ORDER))
    s["small_group"] = SMALL_GROUP
    return s


def finite(v) -> bool:
    return isinstance(v, (int, float)) and not (isinstance(v, float) and math.isnan(v))


# ------------------------------------------------------------------------------------------------ method text
def method(CAL: dict | None, ETG: dict | None) -> str:
    """How the main mismatches and the points figures are worked out (Method section)."""
    if not CAL or not ETG:
        return ""
    E, b, y = CAL["edges"], ETG["base"], years(CAL["fitted_on"])
    lab = {"epa_db": "passing", "epa_rush": "the run game", "pressure": "pass rush against protection", "expl_pass": "big passing plays"}
    rec = ", ".join(f"{lab[m]} {E['notable_by_measure'][m]['right']:.0%} of {E['notable_by_measure'][m]['cases']}" for m in lab if m in E["notable_by_measure"])
    miss = ETG["measures"]["epa_db"]["margin"]["oos_mae_without"]
    ep = ETG["measures"]["expl_pass"]["points"]["coef_per_unit"]
    g, gt = gap_record(CAL), gap_text(CAL)
    if not g:
        return ""
    bk = g["back"]
    rec = ", ".join(f"{lab[m]} {g['by']['notable'][m]['hits']} of {g['by']['notable'][m]['cases']}" for m in lab if m in g["by"]["notable"])
    fwd = ("" if not g["fwd"] else
           f" {gt['forward']} By measure at {size_words(g, 'notable')}: "
           + ", ".join(f"{lab[m]} {g['fwd_by']['notable'][m]['hits']} of {g['fwd_by']['notable'][m]['cases']}" for m in lab if m in g["fwd_by"]["notable"]) + ".")
    return (f"<p><b>Main mismatches.</b> Only four measures can be one, because they are the ones that passed the {y} backtest: passing, the run game, pass rush against "
            f"protection, and big passing plays. The gap score adds the two units' effects after shrinkage, in standard deviations. A main mismatch needs a score of "
            f"{E['notable']:.1f} or more. Looking back at {y}, gaps that size went the right way for the unit in {of_cases(bk['notable'])}: {rec}. "
            f"Gaps of {size_words(g, 'mid')} went the right way in {of_cases(bk['mid'])}, so they are listed separately as smaller gaps. "
            f"Gaps {size_words(g, 'small')} went the right way in {of_cases(bk['small'])} and are not listed.</p>"
            f"<p><b>Look-back and forward record.</b> {gt['lookback']}{fwd}</p>"
            f"<p><b>Points.</b> For the two teams overall, each 1.0 of gap score went with {b['margin_per_unit_gap']:.2f} points of final margin in {ETG['games']} games, plus "
            f"{b['home_field']:.2f} for the home side. In a look-back test on those games, the gap alone missed the final margin by {miss:.1f} points on average, so it is a way "
            f"to read the gap and not a forecast. Each season was left out of that points fit in turn, but the gap scores themselves use a calibration fitted on all of {y}, so "
            f"no season in the test was unseen. It does not use injuries, the quarterback named to start or the Insularity NFL Forecast. For passing and the run game, the figure "
            f"is expected points for that unit and not margin: the expected EPA per play above or below a league-average matchup times the league's average dropbacks or designed "
            f"runs per team and game. In the same look-back, {margin_clause('epa_db', ETG, False)}; {margin_clause('epa_rush', ETG, False)}. For big passing plays the figure is the {ep:.1f} "
            f"points each 1.0 added to that offence's score. Pass rush against protection has no tested points figure of its own. The unit gaps are parts of the overall gap "
            f"and are not added together.</p>" + corrections(CAL))
